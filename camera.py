# camera.py
# =============================================================================
# 摄像头与人脸识别核心模块 — 消息队列架构
#
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 本模块采用「生产者-消费者」消息队列架构，
# 将视频流帧读取与人脸识别处理完全解耦：
#
#   主线程（生产者）：
#     读摄像头 → 每3秒截图送队列 → 画缓存方框（无锁直读） → JPEG编码
#     速度：~3ms/帧 = 30fps（真正流畅，99%帧零额外开销）
#
#   识别线程（消费者）：
#     从队列取帧 → 缩小图片 → HOG检测人脸 → 提取特征 → 比对 → 更新缓存
#     速度：200-400ms/次（后台异步，完全不影响视频帧率）
#
# 视频帧上仅画人脸方框（不显示名字），
# 识别结果通过 get_recognized_results() 方法供 API 接口调用，
# 前端在侧边面板中轮询展示识别结果。
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#
# 依赖库：
# - cv2 (OpenCV): 图像处理、摄像头操作
# - face_recognition: 人脸检测与识别（基于 dlib）
# - queue: Python 标准库的线程安全消息队列
# - threading: 多线程支持
# - numpy: 高性能数值计算
# - traceback: 异常堆栈追踪，用于调试
# =============================================================================

import cv2
import face_recognition
import os
import json
import threading
import time
import numpy as np
import queue
import traceback

# 从我们自己写的 database.py 里导入数据库相关组件
# SessionLocal: 数据库会话工厂，调用 SessionLocal() 创建新的数据库连接
# User: 用户表的 ORM 模型类，对应数据库中的 users 表
from database import SessionLocal, User


class VideoCamera:
    """
    视频摄像头类 — 消息队列架构

    核心设计理念：视频流帧读取与人脸识别完全解耦

    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    旧架构的卡顿原因（已解决）：
    1. 主线程每帧都执行 frame.copy() 给识别线程 → 每秒30次内存复制
    2. 识别线程紧密循环不休息 → CPU 被识别线程独占
    3. 视频帧上要渲染名字文字和背景条 → 额外的图像处理开销
    4. 拍照录入时与识别线程争夺 CPU → 系统过载导致崩溃

    新架构的解决方案：
    1. 时间驱动截图（每3秒一次），99%的帧零额外复制 → 几乎无开销
    2. 识别线程在队列为空时阻塞休眠（2秒超时） → 空闲时零CPU消耗
    3. 视频帧只画矩形方框（无锁直读） → 最简渲染 + 零锁竞争
    4. 队列自动节流 → 识别线程不会过载，拍照不受影响
    5. gen_frames() 去掉 Windows 有害的 sleep 帧率控制 → 帧率由硬件驱动
    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    """

    def __init__(self, open_camera=True):
        """
        初始化摄像头和人脸识别系统

        参数：
        -----
        open_camera : bool
            True  = 打开摄像头（用于视频监控和拍照录入）
            False = 不打开摄像头（仅用于上传照片时操作人脸数据库）
        """

        # ===================================================================
        # 第一部分：摄像头初始化
        # ===================================================================
        if open_camera:
            # 打开系统默认摄像头（编号0），使用 DirectShow 后端
            # cv2.CAP_DSHOW 是 Windows 专用的视频捕获后端，打开速度更快、更稳定
            self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)

            # 设置摄像头分辨率为 640×480
            # 更高的分辨率（如1080p）会让人脸识别计算量暴增
            # 640×480 在画质和性能之间取得了很好的平衡
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

            # 设置摄像头帧率为 30fps
            self.cap.set(cv2.CAP_PROP_FPS, 30)

            # 【关键优化】将摄像头内部缓冲区大小设为 1
            # 默认情况下摄像头会缓存多帧旧画面，导致画面看起来有延迟
            # 设为 1 后，每次 cap.read() 都能读到最新的实时画面
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            if not self.cap.isOpened():
                print("[错误] 无法打开摄像头！请检查摄像头是否被其他程序占用。")
        else:
            self.cap = None

        # ===================================================================
        # 第二部分：人脸数据库（内存中的已知人脸列表）
        # ===================================================================
        # 存储所有已知人脸的 128 维特征向量
        # 例如：[array([0.12, -0.04, ...]), array([-0.08, 0.15, ...])]
        self.known_encodings = []

        # 存储对应的人名，与 known_encodings 顺序一一对应
        # 例如：["张三", "李四"]
        self.known_names = []

        # ===================================================================
        # 第三部分：线程锁（保护多个线程共享的数据）
        # ===================================================================
        # 使用不同的锁保护不同的数据，减少锁竞争（比用一把大锁更高效）
        # 一个线程拿到锁（开门）操作数据时，其他线程必须等它释放锁（关门）才能操作
        # 人脸框位置锁 —— 保护 _cached_boxes
        # 写入方：识别线程（更新框位置）  读取方：主线程（画框）
        self._box_lock = threading.Lock()

        # 识别结果锁 —— 保护 _recognized_results
        # 写入方：识别线程（更新识别结果）  读取方：API 请求线程（返回给前端）
        self._result_lock = threading.Lock()

        # 人脸数据锁 —— 保护 known_encodings 和 known_names
        # 写入方：add_face / remove_face  读取方：识别线程（比对时）
        self._data_lock = threading.Lock()

        # 原始帧锁 —— 保护 _latest_raw_frame
        # 写入方：主线程（每帧更新）  读取方：API 请求线程（拍照录入时）
        self._frame_lock = threading.Lock()

        # ===================================================================
        # 第四部分：缓存数据（线程间通信的桥梁）
        # ===================================================================

        # 缓存的人脸框位置（主线程用来在视频帧上画方框）
        # 格式：[(top, right, bottom, left, color), ...]
        # 只存坐标和颜色，没有名字。视频帧上不显示名字。
        # 颜色含义：(0,255,0) 绿色=已识别  (0,0,255) 红色=未知
        self._cached_boxes = []

        # 识别结果列表（供前端侧边栏显示）
        # 格式：[{"name": "张三", "time": "14:30:05"}, ...]
        # 前端通过 GET /api/recognized 接口每 1.5 秒轮询获取
        self._recognized_results = []

        # 最新的原始帧（未画框的干净画面，供拍照录入使用）
        self._latest_raw_frame = None

        # ===================================================================
        # 第五部分：消息队列（核心架构组件）
        # ===================================================================
        # maxsize=1 表示队列最多只存 1 帧画面
        # 当新帧到来时，先清除旧帧再放入新帧
        # 这样识别线程始终处理最新画面，不会积压旧帧浪费时间
        self._recognition_queue = queue.Queue(maxsize=1)

        # ===================================================================
        # 第六部分：识别线程控制
        # ===================================================================
        self._recognition_running = False   # 识别线程是否应该继续运行
        self._recognition_thread = None     # 识别线程的 Thread 对象引用

        # ===================================================================
        # 第七部分：时间驱动的识别调度
        # ===================================================================
        # 改用 time.time() 计时（与帧率无关，间隔恒定）
        # 将视频流的「截图送识别」和「更新拍照缓存」用同一次 copy 完成
        #   - 识别截图：每 3 秒一次（CPU 密集，间隔要长，减少 GIL 竞争）
        #   - 拍照缓存：跟随识别截图更新（最多 3 秒延迟，对录入无影响）
        # 相比旧方案（每8帧=267ms），识别频率降低 11 倍，CPU 压力大幅下降
        self._last_snapshot_time = 0            # 上次送识别的时间戳
        self._RECOGNITION_INTERVAL = 3.0        # 识别间隔（秒），可根据需要调整

        # ===================================================================
        # 第八部分：numpy 缓存（加速人脸距离计算）
        # ===================================================================
        # 将 known_encodings 列表转成 numpy 二维数组后缓存
        # face_distance() 用 numpy 数组比用 Python 列表快 10-100 倍
        # 当添加/删除人脸时设为 None，下次调用 _get_np_encodings() 时自动重建
        self._np_encodings = None

        # ===================================================================
        # 第九部分：从数据库加载已有人脸
        # ===================================================================
        self._load_known_faces()

    # =========================================================================
    # 数据库加载方法
    # =========================================================================

    def _load_known_faces(self):
        """
        从 MySQL 数据库加载所有已知人脸的特征数据到内存

        加载流程：
        1. 创建数据库会话（连接）
        2. 查询 users 表所有记录（等价于 SELECT * FROM users）
        3. 将每条记录的 name 和 face_encoding 加载到内存列表
        4. 关闭数据库会话

        数据库中的 face_encoding 字段是 JSON 字符串，
        内容是 128 个浮点数组成的数组，例如：'[0.12, -0.04, 0.07, ...]'
        使用 json.loads() 解析为 Python 列表后存入 self.known_encodings
        """
        db = SessionLocal()

        try:
            # 查询所有用户记录
            users = db.query(User).all()

            for user in users:
                self.known_names.append(user.name)
                # JSON 字符串 → Python 列表
                # 例如：'[0.12, -0.04, ...]' → [0.12, -0.04, ...]
                encoding = json.loads(user.face_encoding)
                self.known_encodings.append(encoding)

            print(f"[信息] 共从数据库加载了 {len(users)} 个已知人脸")

        except Exception as e:
            print(f"[错误] 从数据库加载人脸失败: {e}")
            traceback.print_exc()

        finally:
            # 无论成功还是失败都要关闭数据库连接，防止连接泄漏
            db.close()

    # =========================================================================
    # numpy 缓存方法
    # =========================================================================

    def _get_np_encodings(self):
        """
        获取 numpy 格式的已知人脸编码（带缓存 + 双重检查锁定）

        为什么要缓存？
        face_recognition.face_distance() 内部需要 numpy 数组。
        如果每次调用都从 Python 列表转换，100 个人脸就要转 100 次。
        缓存后只需转换 1 次，后续直接复用。

        双重检查锁定模式（双重检查锁的写法）：
        先不加锁检查是否需要重建（快速路径），
        只有确实需要重建时才加锁（避免不必要的锁开销），
        加锁后再检查一次（防止其他线程已经重建了）。
        """
        if self._np_encodings is None and len(self.known_encodings) > 0:
            with self._data_lock:
                if self._np_encodings is None and len(self.known_encodings) > 0:
                    self._np_encodings = np.array(self.known_encodings)
        return self._np_encodings

    # =========================================================================
    # 识别线程管理
    # =========================================================================

    def _start_recognition(self):
        """
        启动后台人脸识别线程

        设置为 daemon（守护）线程：主程序退出时线程自动终止，不会阻止退出。
        线程名设为 "FaceRecognitionWorker"，方便在调试时识别是哪个线程。
        """
        if self._recognition_thread is not None and self._recognition_thread.is_alive():
            return  # 线程已经在运行，不重复启动

        self._recognition_running = True
        self._recognition_thread = threading.Thread(
            target=self._recognition_worker,
            daemon=True,
            name="FaceRecognitionWorker"
        )
        self._recognition_thread.start()
        print("[信息] ✓ 后台人脸识别线程已启动（消息队列模式）")

    def _recognition_worker(self):
        """
        后台人脸识别工作线程 — 消息队列的消费者

        工作流程（循环执行）：
        ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        1. 从消息队列取出一帧画面（阻塞等待，空闲时零CPU消耗）
        2. 将画面缩小到 1/4 尺寸（160×120，减少 16 倍计算量）
        3. 使用 HOG 模型检测人脸位置
        4. 提取每张人脸的 128 维特征向量
        5. 与已知人脸库比对（计算欧氏距离）
        6. 更新缓存数据（人脸框位置 + 识别结果名字）
        ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

        安全机制：
        - 所有操作包裹在 try/except 中，任何异常都不会导致线程崩溃退出
        - 异常后休眠 0.5 秒，避免进入紧密错误循环浪费 CPU
        - _recognition_running 标志控制线程优雅退出
        """
        print("[信息] 识别线程开始工作（消息队列模式）...")

        while self._recognition_running:
            try:
                # ── 步骤1：从消息队列取帧 ──
                # timeout=2.0 秒：队列为空时最多等 2 秒
                # 超时后回到 while 检查 _recognition_running，这样停止线程时最多等 2 秒
                # 识别间隔已设为 3 秒，2 秒超时足够接收下一次截图
                try:
                    frame = self._recognition_queue.get(timeout=2.0)
                except queue.Empty:
                    # 队列为空不是错误，只是暂时没有新画面需要处理
                    continue

                # ── 步骤2：缩小图片 ──
                # 缩小到原来的 1/4（160×120），面积只有原来的 1/16
                # 这大幅减少了后续人脸检测和特征提取的计算量
                small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)

                # BGR → RGB 颜色空间转换
                # OpenCV 默认使用 BGR 格式，而 face_recognition 库需要 RGB 格式
                rgb_small = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)

                # ── 步骤3：检测人脸位置 ──
                # model="hog" 使用 HOG（方向梯度直方图）特征检测器
                # HOG 在 CPU 上运行很快，比 CNN 模型快 5-10 倍
                # CNN 虽然更准确但需要 GPU，我们用 CPU 版 dlib 所以选 HOG
                face_locations = face_recognition.face_locations(
                    rgb_small, model="hog"
                )

                # 没有检测到人脸时，清空所有缓存数据
                if not face_locations:
                    with self._box_lock:
                        self._cached_boxes = []
                    with self._result_lock:
                        self._recognized_results = []
                    continue

                # ── 步骤4：提取人脸特征向量 ──
                # 对每张检测到的人脸提取 128 维的特征向量
                # 这是整个流程中最耗时的操作（约 100-200ms）
                # 因为是 C++ 实现的，会释放 GIL，所以不会阻塞主线程
                face_encodings = face_recognition.face_encodings(
                    rgb_small, face_locations
                )

                # ── 步骤5：逐个与已知人脸比对 ──
                new_boxes = []
                new_results = []
                np_enc = self._get_np_encodings()   # 获取 numpy 缓存的已知人脸
                now_str = time.strftime("%H:%M:%S")  # 当前时间（用于前端显示）

                for (top, right, bottom, left), face_encoding in zip(
                    face_locations, face_encodings
                ):
                    name = "Unknown"
                    # 红色（BGR格式）表示未识别的陌生人
                    color = (0, 0, 255)

                    # 如果有已知人脸数据，进行距离比对
                    if np_enc is not None and len(np_enc) > 0:
                        # face_distance() 返回与每个已知人脸的欧氏距离数组
                        # 距离越小 = 越像，距离越大 = 越不像
                        distances = face_recognition.face_distance(
                            np_enc, face_encoding
                        )
                        best_idx = distances.argmin()  # 找到最相似的人脸索引

                        # 欧氏距离 < 0.5 认为是同一个人
                        if distances[best_idx] < 0.5:
                            with self._data_lock:
                                # 安全检查：索引是否仍然有效
                                # （比对期间可能有人被管理员删除了）
                                if best_idx < len(self.known_names):
                                    name = self.known_names[best_idx]
                            # 绿色（BGR格式）表示已成功识别的已知人员
                            color = (0, 255, 0)

                    # 坐标还原：前面缩小了 4 倍，这里 ×4 还原到原始 640×480 尺寸
                    new_boxes.append((
                        top * 4, right * 4, bottom * 4, left * 4, color
                    ))
                    new_results.append({"name": name, "time": now_str})

                # ── 步骤6：更新缓存数据（加锁保护线程安全） ──
                with self._box_lock:
                    self._cached_boxes = new_boxes

                with self._result_lock:
                    self._recognized_results = new_results

            except Exception as e:
                # 捕获所有异常，绝不让识别线程崩溃退出
                # 线程崩溃会导致识别功能完全停止
                print(f"[错误] 识别线程异常: {e}")
                traceback.print_exc()
                # 短暂等待，避免异常时陷入紧密错误循环浪费 CPU
                time.sleep(0.5)

        print("[信息] 识别线程已正常停止")

    # =========================================================================
    # 帧获取方法（供视频流使用）
    # =========================================================================

    def get_frame(self):
        """
        获取处理后的视频帧 — 仅画人脸方框，不画名字

        这是主线程调用的核心方法，每秒调用约 30 次。
        为了保证 30fps 的流畅帧率，此方法的处理时间必须控制在 10ms 以内。

        返回：
        -----
        bytes 或 None
            成功：JPEG 编码的图像字节流（可直接发送给浏览器）
            失败：None（摄像头不可用或读取失败时）

        处理流程（每帧约 3-6ms，99% 的帧零额外复制）：
        ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        1. 读取摄像头画面                      → ~3ms（硬件读取）
        2. 时间驱动截图（每3秒才copy+送队列一次）→ 平时 0ms
        3. 画缓存的人脸方框（无锁直读）          → <1ms（简单绘图）
        4. 编码为 JPEG 字节流                   → ~3ms（图像压缩）
        总计：约 3-6ms/帧 = 真正的 30fps 流畅体验
        ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

        视频帧上的人脸方框颜色含义：
        - 绿色方框 = 已识别出的已知人员
        - 红色方框 = 未知人脸（陌生人或未录入的人）
        人名不在视频画面上显示，而是在前端侧边面板中展示。
        """
        # 检查摄像头是否可用
        if self.cap is None or not self.cap.isOpened():
            return None

        try:
            # ── 1. 读取一帧画面 ──
            success, frame = self.cap.read()
            if not success or frame is None:
                return None

            # ── 2. 时间驱动截图 —— 每 N 秒截取一帧送入后台识别 ──
            # 与「每8帧跳帧」不同，改用 time.time() 真实时间驱动
            # 好处：间隔恒定（不随帧率波动），3秒间隔让 CPU 几乎全给视频流
            # 一次 copy 同时用于「拍照缓存」和「识别队列」，不做二次复制
            now = time.time()
            if now - self._last_snapshot_time >= self._RECOGNITION_INTERVAL:
                self._last_snapshot_time = now

                # 截取干净帧（仅此处 copy，99% 的帧完全无 copy 操作）
                snapshot = frame.copy()

                # 更新原始帧缓存（拍照录入用，在画框之前保存的干净画面）
                with self._frame_lock:
                    self._latest_raw_frame = snapshot

                # 投递到识别队列（复用同一份 snapshot，不做二次 copy）
                try:
                    # 先清除队列中的旧帧（确保识别线程处理的是最新画面）
                    try:
                        self._recognition_queue.get_nowait()
                    except queue.Empty:
                        pass
                    self._recognition_queue.put_nowait(snapshot)
                except Exception:
                    pass  # 投递失败不影响视频流，下次再投递

                # 线程自愈检查（仅在截图时检查，每 N 秒一次，不占每帧时间）
                if self._recognition_thread is None or not self._recognition_thread.is_alive():
                    if self._recognition_running:
                        print("[警告] 识别线程意外停止，正在自动重启...")
                    self._start_recognition()

            # ── 3. 画缓存的人脸方框 ──
            # 无锁直读 _cached_boxes 引用（CPython GIL 保证引用赋值原子性）
            # 识别线程整体替换 _cached_boxes = new_list，不会出现半更新状态
            # 最多读到上一次的框位置，对视觉效果毫无影响
            boxes = self._cached_boxes
            for (top, right, bottom, left, color) in boxes:
                cv2.rectangle(frame, (left, top), (right, bottom), color, 2)

            # ── 6. 编码为 JPEG 字节流 ──
            # quality=65：画质足够清晰，文件体积更小，网络传输更快
            ret, jpeg = cv2.imencode(
                '.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 65]
            )

            if not ret:
                return None

            return jpeg.tobytes()

        except Exception as e:
            # 捕获所有异常，防止视频流因为一帧的错误而完全中断
            print(f"[错误] get_frame 异常: {e}")
            traceback.print_exc()
            return None

    def get_current_frame(self):
        """
        获取最新的原始帧（供拍照录入功能使用）

        返回缓存的原始画面（未画任何标注），线程安全。
        此方法不直接读取摄像头，而是返回主线程缓存的最新帧，
        避免了多线程同时访问摄像头硬件的问题。

        返回：
        -----
        numpy.ndarray 或 None
            成功：BGR 格式的原始图像矩阵
            失败：None（摄像头未开启时）
        """
        with self._frame_lock:
            if self._latest_raw_frame is not None:
                return self._latest_raw_frame.copy()
            return None

    # =========================================================================
    # 识别结果获取方法
    # =========================================================================

    def get_recognized_results(self):
        """
        获取当前的人脸识别结果（供前端侧边栏 API 使用）

        前端通过 GET /api/recognized 接口每 1.5 秒轮询一次此方法的结果，
        在视频画面旁边的侧边面板中展示识别到的人。

        返回：
        -----
        list: 识别结果列表
            示例：[
                {"name": "张三", "time": "14:30:05"},
                {"name": "Unknown", "time": "14:30:05"}
            ]
        """
        with self._result_lock:
            return list(self._recognized_results)

    def get_last_recognized(self):
        """
        获取最近一帧识别到的人名列表（供日志系统使用）

        日志系统通过此方法获取识别到的人名，
        并按照去重规则（60秒内同一人只记录一次）写入日志文件。

        返回：
        -----
        list: 人名列表，例如 ["张三", "Unknown"]
        """
        with self._result_lock:
            return [r["name"] for r in self._recognized_results]

    # =========================================================================
    # 人脸管理方法
    # =========================================================================

    def check_face_exists(self, face_encoding):
        """
        检查人脸是否已存在于数据库中（防止重复录入）

        原理：计算新人脸与所有已知人脸的欧氏距离。
        距离 < 0.5 → 认为是同一个人（已存在，拒绝录入）
        距离 ≥ 0.5 → 认为是不同的人（不存在，允许录入）

        参数：
        -----
        face_encoding : numpy.ndarray
            待检测的人脸特征向量（128 维）

        返回：
        -----
        tuple: (是否存在, 匹配到的名字或 None)
            - (True, "张三") → 已存在相似人脸，拒绝录入
            - (False, None)  → 数据库中无相似人脸，可以录入
        """
        with self._data_lock:
            if len(self.known_encodings) == 0:
                return False, None

            # 计算与每个已知人脸的欧氏距离
            distances = face_recognition.face_distance(
                self.known_encodings, face_encoding
            )
            min_distance = distances.min()
            best_idx = distances.argmin()

            if min_distance < 0.5:
                matched_name = self.known_names[best_idx]
                print(f"[信息] 检测到相似人脸: {matched_name}，距离={min_distance:.3f}")
                return True, matched_name

        return False, None

    def add_face(self, name, image):
        """
        录入新人脸（拍照录入和上传录入共用此方法）

        参数：
        -----
        name  : str             - 人名（也会作为图片文件名）
        image : numpy.ndarray   - OpenCV 格式的图像（BGR 颜色格式）

        返回：
        -----
        tuple: (是否成功, 提示消息字符串)

        处理流程（5步）：
        1. BGR→RGB 颜色转换，提取 128 维人脸特征向量
        2. 与已有人脸比对，检查是否重复录入
        3. 保存图片到 faces/ 文件夹（图片存磁盘，不存数据库）
        4. 写入 MySQL 数据库（特征向量转为 JSON 字符串存储）
        5. 更新内存列表（即时生效，无需重启程序就能识别新人）
        """
        try:
            # ── 步骤1：提取人脸特征 ──
            # BGR → RGB 颜色转换（OpenCV用BGR，face_recognition用RGB）
            rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            encodings = face_recognition.face_encodings(rgb_image)

            if len(encodings) == 0:
                return False, "图片中没有检测到人脸，请确保脸部清晰可见"

            # 取第一张检测到的人脸的特征向量
            new_encoding = encodings[0]

            # ── 步骤2：重复检查 ──
            exists, matched_name = self.check_face_exists(new_encoding)
            if exists:
                return False, f"该人脸与已录入的 [{matched_name}] 相似度过高，无法重复录入"

            # ── 步骤3：保存图片到磁盘 ──
            faces_dir = "faces"
            if not os.path.exists(faces_dir):
                os.makedirs(faces_dir)

            filepath = os.path.join(faces_dir, f"{name}.jpg")
            cv2.imwrite(filepath, image)
            print(f"[信息] 照片已保存到: {filepath}")

            # ── 步骤4：写入数据库 ──
            db = SessionLocal()
            try:
                # numpy 数组不能直接存数据库，需要转换链：
                # numpy.ndarray → .tolist() → Python list → json.dumps() → JSON 字符串
                db_user = User(
                    name=name,
                    image_path=filepath,
                    face_encoding=json.dumps(new_encoding.tolist())
                )
                db.add(db_user)
                db.commit()
                print(f"[信息] 用户 {name} 已写入数据库")
            except Exception as e:
                db.rollback()
                print(f"[错误] 数据库写入失败: {e}")
                return False, f"数据库写入失败: {str(e)}"
            finally:
                db.close()

            # ── 步骤5：更新内存数据（加锁保护，即时生效） ──
            with self._data_lock:
                self.known_encodings.append(new_encoding)
                self.known_names.append(name)
                # 清除 numpy 缓存，下次识别时会自动重建新的缓存
                self._np_encodings = None

            print(f"[成功] ✓ 成功录入 {name}，数据库现有 {len(self.known_names)} 人")
            return True, f"成功录入 {name}"

        except Exception as e:
            print(f"[错误] 录入失败: {e}")
            traceback.print_exc()
            return False, f"录入失败: {str(e)}"

    def remove_face(self, name):
        """
        从内存中移除指定人名的人脸数据

        当管理员在管理页面删除某人时调用此方法。
        从 known_names 和 known_encodings 中移除对应记录，
        被删除的人立即不会再被识别到。

        参数：name - 要删除的人名
        """
        with self._data_lock:
            # 查找所有匹配的索引（可能存在同名多条记录）
            indices = [i for i, n in enumerate(self.known_names) if n == name]
            # 从后往前删除，避免删除后索引错位
            for i in reversed(indices):
                self.known_names.pop(i)
                self.known_encodings.pop(i)
            if indices:
                # 清除 numpy 缓存，下次识别时自动重建
                self._np_encodings = None
                print(f"[信息] 已从内存中移除 {name} 的人脸数据")

    # =========================================================================
    # 资源释放
    # =========================================================================

    def release(self):
        """
        释放摄像头资源并停止后台识别线程

        释放顺序（很重要！必须先停线程再释放硬件）：
        1. 停止识别线程（设置停止标志 → 等待线程结束）
        2. 清空消息队列（释放队列中残留的帧数据）
        3. 释放摄像头硬件（关闭设备，让其他程序可以使用）
        4. 清空缓存数据（释放内存）

        为什么这个顺序很重要？
        如果先释放摄像头再停线程，线程可能会尝试处理已被释放的资源，
        导致程序崩溃或产生不可预期的错误。
        """
        # ── 1. 停止识别线程 ──
        self._recognition_running = False
        if self._recognition_thread is not None:
            # join(timeout=3)：等待线程结束，最多等 3 秒
            # 如果 3 秒后线程还没结束（可能卡住了），就不再等待
            self._recognition_thread.join(timeout=3)
            self._recognition_thread = None
            print("[信息] 识别线程已停止")

        # ── 2. 清空消息队列 ──
        while not self._recognition_queue.empty():
            try:
                self._recognition_queue.get_nowait()
            except queue.Empty:
                break

        # ── 3. 释放摄像头硬件 ──
        if self.cap is not None and self.cap.isOpened():
            self.cap.release()
            print("[信息] 摄像头资源已释放")

        # ── 4. 清空缓存数据 ──
        self._cached_boxes = []
        self._recognized_results = []
        self._latest_raw_frame = None

    def __del__(self):
        """
        析构函数 — 对象被 Python 垃圾回收器销毁时自动调用

        确保资源在对象销毁时被正确释放。
        但最佳实践是显式调用 release() 来释放资源，
        因为 __del__ 的调用时机不确定。
        """
        try:
            self.release()
        except Exception:
            pass
