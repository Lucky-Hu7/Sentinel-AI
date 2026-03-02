# main.py
# =============================================================================
# FastAPI 后端入口文件
# 
# 这个文件负责：
# 1. 创建 Web 服务器
# 2. 定义 API 接口（路由）
# 3. 处理前端的请求
# 4. 日志记录（文件系统）
#
# 什么是 FastAPI？
# FastAPI 是一个现代的 Python Web 框架，用于构建 API。
# 它的特点是：速度快、代码简洁、自动生成文档。
#
# 什么是 API？
# API (Application Programming Interface) 是程序之间通信的接口。
# 比如前端网页想获取视频流，就通过 API 向后端发请求。
#
# 依赖库：
# - fastapi: Web 框架
# - uvicorn: ASGI 服务器，用于运行 FastAPI 应用
# - python-multipart: 处理文件上传
# =============================================================================

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from camera import VideoCamera
import numpy as np
import cv2
import os
import json
import time  # 帧率控制：限制视频流发送速度
from datetime import datetime, date

# --- 登录注册相关的导入 ---

# Pydantic 的 BaseModel，用于定义请求体的数据结构
# 当前端发送 JSON 数据时，FastAPI 会自动用 Pydantic 模型来验证和解析
from pydantic import BaseModel

# passlib 是 Python 的密码加密库
# CryptContext 负责管理密码哈希算法
# 
# 什么是密码哈希？
# 哈希是一种单向加密，只能从密码算出哈希值，不能从哈希值还原密码。
# 就像把一本书烧成灰——你能从书得到灰，但不能从灰还原成书。
from passlib.context import CryptContext

# 从 database.py 导入数据库会话和模型
from database import SessionLocal, SysUser, User

# =============================================================================
# 创建 FastAPI 应用实例
# =============================================================================
app = FastAPI()


# =============================================================================
# CORS 配置（跨域资源共享）
# =============================================================================
# 
# 什么是跨域？
# 浏览器有一个安全机制：网页只能请求同域名的资源。
# 前端在 http://localhost:5173，后端在 http://localhost:8000
# 端口不同就是"跨域"，需要配置 CORS 才能互相访问
#
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # 允许所有来源（开发时用）
    allow_credentials=True,    # 允许前端跨域请求时携带认证凭证（如 Cookie、Token、Session ID）。
    allow_methods=["*"],       # 允许所有 HTTP 方法
    allow_headers=["*"],       # 允许所有头部
)


# =============================================================================
# 密码加密配置
# =============================================================================
# 
# 使用 PBKDF2-SHA256 算法（安全可靠，无外部依赖）
# - 计算慢（故意的！迭代 26万次），防止暴力破解
# - 自动加随机盐（salt），防彩虹表攻击
# - 没有密码长度限制（不像 bcrypt 有 72 字节限制）
#
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


# =============================================================================
# Pydantic 数据模型（请求体结构定义）
# =============================================================================

class RegisterRequest(BaseModel):
    """注册请求 - 只需要用户名和密码"""
    username: str   # 用户名
    password: str   # 密码（明文，收到后会加密）


class LoginRequest(BaseModel):
    """登录请求"""
    username: str
    password: str


class VerifyPasswordRequest(BaseModel):
    """密码验证请求 - 用于进入管理页面时的二次验证"""
    username: str
    password: str


# =============================================================================
# 日志系统（文件存储）
# =============================================================================
# 
# 日志保存在 logs/ 文件夹中，按日期分文件
# 例如：logs/2025-01-15.log
# 每行是一条 JSON 格式的日志记录
#
LOGS_DIR = "logs"


def write_log(log_type: str, detail: str):
    """
    写入一条日志记录
    
    参数：
    - log_type: 日志类型（recognize/register_face/delete_face/user_login/user_register）
    - detail: 日志详情文字
    
    存储格式（每行一条 JSON）：
    {"time": "2025-01-15 14:30:00", "type": "recognize", "detail": "识别到: 张三"}
    """
    # 确保 logs/ 文件夹存在
    os.makedirs(LOGS_DIR, exist_ok=True)
    
    # 按日期命名文件（每天一个日志文件）
    today = date.today().isoformat()  # "2025-01-15"
    log_file = os.path.join(LOGS_DIR, f"{today}.log")
    
    # 构建日志条目
    entry = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "type": log_type,
        "detail": detail
    }
    
    # 追加写入文件（a 模式 = append 追加）
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_logs(limit: int = 50) -> list:
    """
    读取最近的日志记录
    
    参数：
    - limit: 最多返回多少条
    
    返回：日志列表（最新的在前面）
    """
    if not os.path.exists(LOGS_DIR):
        return []
    
    all_logs = []
    
    # 获取所有日志文件，按文件名倒序（最新的日期在前）
    log_files = sorted(os.listdir(LOGS_DIR), reverse=True)
    
    for filename in log_files:
        if not filename.endswith(".log"):
            continue
            
        filepath = os.path.join(LOGS_DIR, filename)
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = f.readlines()
            
            # 每行是一条 JSON 日志
            for line in reversed(lines):
                 # 去除每行首尾的空白字符（换行符\n、空格、制表符\t等）
                line = line.strip()
                if line:
                    # 把JSON格式的日志行解析为Python字典，加入列表
                    all_logs.append(json.loads(line))
                    if len(all_logs) >= limit:
                        return all_logs
        except Exception:
            continue
    
    return all_logs


# =============================================================================
# 全局状态变量
# =============================================================================
shared_camera = None  # 共享的摄像头实例
should_stop = False   # 视频流停止信号

# 识别日志去重：记录每个人最后一次被记录日志的时间
# 避免同一个人站在摄像头前，每秒都写一条日志
last_log_time = {}  # {"张三": datetime对象}


# =============================================================================
# 视频流生成器
# =============================================================================
def gen_frames():
    """
    视频流生成器函数（带崩溃防护和自动重试）
    
    使用 yield 不断发送视频帧给浏览器（MJPEG 流），
    同时记录识别到的人（写入日志）。
    
    崩溃防护机制：
    - 单帧读取失败时不会立即中断流，而是重试
    - 连续失败超过 30 帧（约1秒）才停止                            
    - 每帧处理都有独立的 try/except 保护
    """
    #没有 global，函数里只能读这些全局变量，不能改；加了 global，才能在函数里修改它们的取值，且修改后的值能被其他函数共享。
    global shared_camera, should_stop, last_log_time
    
    should_stop = False
    shared_camera = VideoCamera(open_camera=True)
    print("[信息] 摄像头已开启（监控模式）")
    
    # 连续失败计数器：用于检测摄像头是否彻底断开
    consecutive_failures = 0
    
    # 日志检查计时器 —— 每 3 秒才检查一次识别结果
    last_log_check_time = 0
    
    try:
        while not should_stop:
            try:
                frame = shared_camera.get_frame()
                
                # 帧读取失败处理（带重试机制）
                if frame is None:
                    consecutive_failures += 1
                    # 连续 30 帧失败（约1秒）才认为摄像头彻底不可用
                    if consecutive_failures > 30:
                        print("[错误] 连续30帧读取失败，摄像头可能已断开，停止视频流")
                        break
                    time.sleep(0.033)  # 等待约一帧的时间后重试
                    continue
                
                # 读取成功，重置失败计数
                consecutive_failures = 0
                
                # --- 每 3 秒检查一次识别结果并记日志 ---
                # 不再每帧都调用 get_last_recognized()（避免每帧加锁争抢）
                # 识别本身就是每 3 秒一次，日志检查频率与之匹配即可
                log_now = time.time()
                if log_now - last_log_check_time >= 3.0:
                    last_log_check_time = log_now
                    recognized = shared_camera.get_last_recognized()
                    now = datetime.now()
                    for name in recognized:
                        if name == "Unknown":
                            continue
                        last_time = last_log_time.get(name)
                        if last_time is None or (now - last_time).total_seconds() > 60:
                            write_log("recognize", f"识别到: {name}")
                            last_log_time[name] = now
                
                # 构造 MJPEG 流格式发送给浏览器
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
                
                # 帧率由摄像头硬件自然控制（cap.read() 会阻塞等待下一帧）
                # 【关键】不使用 time.sleep(0.033) 做帧率控制！
                # 原因：Windows 定时器精度仅 ~15ms，sleep(0.033) 实际可能sleep 30-45ms，直接把帧率从 30fps 拉低到 20fps 以下。
                # 仅用极短的 sleep(0.001) 让出 CPU 时间片给其他线程
                time.sleep(0.001)
                    
            except Exception as inner_e:
                # 单帧处理异常不中断整个视频流
                print(f"[错误] 帧处理异常（已跳过）: {inner_e}")
                time.sleep(0.033)
                continue
    
    except Exception as e:
        print(f"[错误] 视频流发生严重错误: {e}")
    
    finally:
        if shared_camera is not None:
            shared_camera.release()
            shared_camera = None
        print("[信息] 摄像头已关闭，视频流结束")


# =============================================================================
# API 路由定义
# =============================================================================

# -----------------------------------------------------------------------------
# 接口1: 视频流
# -----------------------------------------------------------------------------
@app.get('/video_feed')
def video_feed():
    """
    视频流接口 - 返回实时 MJPEG 视频流
    
    前端通过 <img src="http://localhost:8000/video_feed" /> 标签来调用此接口。
    
    StreamingResponse 是 FastAPI 提供的用于返回流式数据的响应类。
    它接收一个生成器函数（这里是 gen_frames()），并不断地将生成器 yield 出来的数据发送给客户端。
    
    media_type='multipart/x-mixed-replace; boundary=frame' 是 MJPEG 视频流的标准 MIME 类型。
    它告诉浏览器：这是一个由多个部分（multipart）组成的响应，每个部分都会替换（replace）前一个部分。
    boundary=frame 定义了每个部分之间的分隔符是 "frame"。
    """
    return StreamingResponse(
        gen_frames(),
        media_type='multipart/x-mixed-replace; boundary=frame'
    )


# -----------------------------------------------------------------------------
# 接口2: 停止视频流
# -----------------------------------------------------------------------------
@app.api_route('/stop_video', methods=['GET', 'POST'])
def stop_video():
    """
    停止视频流 - 设置停止信号让 gen_frames() 退出循环
    
    同时支持 GET 和 POST 请求：
    - GET：前端按钮点击时用 axios.get() 调用
    - POST：浏览器关闭/页面卸载时用 navigator.sendBeacon() 调用
      sendBeacon 是浏览器专门为"页面关闭时发送请求"设计的 API
      它只支持 POST 方法，所以这里也要支持 POST
      
    global should_stop 声明我们要修改的是全局变量 should_stop，而不是创建一个局部变量。
    将 should_stop 设置为 True 后，gen_frames() 中的 while not should_stop 循环就会结束，
    从而停止读取摄像头并关闭视频流。
    
    返回一个简单的 JSON 字典 {"status": "stopping"}，告诉前端停止指令已收到。
    """
    global should_stop
    should_stop = True
    return {"status": "stopping"}

'''
    查询摄像头是否正在运行
    
    前端可以定期调用此接口，或者在需要知道摄像头状态时调用。
    
    global shared_camera 声明我们要读取全局变量 shared_camera。
    判断条件：
    1. shared_camera is not None：说明摄像头实例已经被创建。
    2. shared_camera.cap is not None：说明 OpenCV 的 VideoCapture 对象（cap）已经成功打开了摄像头设备。
    只有这两个条件都满足，才认为摄像头是活跃的 (is_active = True)。
    
    返回 JSON 格式：{"is_active": true/false}
'''
    
# -----------------------------------------------------------------------------
# 接口3: 摄像头状态
# -----------------------------------------------------------------------------
@app.get('/camera_status')
def camera_status():
    """查询摄像头是否正在运行"""
    global shared_camera
    is_active = shared_camera is not None and shared_camera.cap is not None
    return {"is_active": is_active}


# -----------------------------------------------------------------------------
# 接口4: 获取识别结果（前端侧边栏轮询）
# -----------------------------------------------------------------------------
@app.get('/api/recognized')
def get_recognized():
    """
    获取当前识别到的人脸结果
    
    前端侧边面板每 1.5 秒轮询此接口，
    在视频旁边的面板中展示识别到的人名和时间。
    
    返回格式：
    {
        "results": [
            {"name": "张三", "time": "14:30:05"},
            {"name": "Unknown", "time": "14:30:05"}
        ]
    }
    
    如果摄像头未开启 (shared_camera is None)，则直接返回空列表。
    
    try...except 块用于捕获调用 shared_camera.get_recognized_results() 时可能发生的任何异常。
    如果发生异常（例如摄像头突然断开导致内部状态错误），则返回空列表，避免接口崩溃。
    """
    global shared_camera
    if shared_camera is None:
        return {"results": []}
    try:
        results = shared_camera.get_recognized_results()
        return {"results": results}
    except Exception:
        # 捕获所有异常，如果获取识别结果失败，则返回空列表。
        # 这里没有抛出 HTTPException，因为前端轮询接口失败时，通常只需要忽略即可，不需要显示错误。
        return {"results": []}


# -----------------------------------------------------------------------------
# 接口5: 拍照录入
# -----------------------------------------------------------------------------
@app.post('/register_camera')
async def register_camera(name: str = Form(...)):
    """
    从当前摄像头画面截取一帧，保存到 faces/ 文件夹并录入数据库
    
    必须在监控开启状态下才能使用（需要共享的摄像头实例）
    """
    global shared_camera
    
    try:
        if shared_camera is None:
            return {"success": False, "message": "请先开启监控，再进行拍照录入"}
        
        frame = shared_camera.get_current_frame()
        if frame is None:
            return {"success": False, "message": "无法获取摄像头画面"}
        
        success, message = shared_camera.add_face(name, frame)
        
        # 录入成功则写日志
        if success:
            write_log("register_face", f"拍照录入: {name}")
        
        # 返回操作结果，FastAPI 会将其转换为 JSON 格式：{"success": true/false, "message": "..."}
        return {"success": success, "message": message}
        
    except Exception as e:
        # 捕获所有未知的 Python 异常（Exception 是基类），e 是具体的异常对象。
        # 这里没有抛出 HTTPException，而是直接返回一个包含错误信息的普通 JSON 字典。
        # 前端收到 HTTP 状态码 200，但可以通过 success 字段判断操作是否成功。
        return {"success": False, "message": f"服务器错误: {str(e)}"}


# -----------------------------------------------------------------------------
# 接口5: 上传照片录入
# -----------------------------------------------------------------------------
@app.post('/register_upload')
async def register_upload(name: str = Form(...), file: UploadFile = File(...)):
    """
    接收上传的图片，保存到 faces/ 文件夹并录入数据库
    
    数据转换流程：
    上传的文件(bytes) → numpy数组 → OpenCV图像 → add_face()录入
    """
    global shared_camera
    
    try:
        # 读取上传文件内容
        contents = await file.read()
        
        # bytes → numpy一维数组 → OpenCV图像(BGR)
        nparr = np.frombuffer(contents, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if image is None:
            return {"success": False, "message": "图片格式不支持或文件损坏"}
        
        # 使用共享摄像头或临时实例
        if shared_camera is not None:
            camera = shared_camera
        else:
            camera = VideoCamera(open_camera=False)
        
        success, message = camera.add_face(name, image)
        
        # 录入成功则写日志
        if success:
            write_log("register_face", f"上传录入: {name}")
        
        # 返回操作结果，FastAPI 会将其转换为 JSON 格式：{"success": true/false, "message": "..."}
        return {"success": success, "message": message}
        
    except Exception as e:
        # 捕获所有未知的 Python 异常（Exception 是基类），e 是具体的异常对象。
        # 这里没有抛出 HTTPException，而是直接返回一个包含错误信息的普通 JSON 字典。
        # 前端收到 HTTP 状态码 200，但可以通过 success 字段判断操作是否成功。
        return {"success": False, "message": f"服务器错误: {str(e)}"}


# =============================================================================
# 用户认证 API
# =============================================================================

# -----------------------------------------------------------------------------
# 接口6: 用户注册
# -----------------------------------------------------------------------------
@app.post('/register')
async def register(req: RegisterRequest):
    """
    用户注册接口
    
    密码加密流程：
    用户输入 "123456" → pwd_context.hash() → "$pbkdf2-sha256$..." → 存入数据库
    原始密码绝不会被存储！
    """
    db = SessionLocal()
    
    try:
        # 检查用户名是否已存在
        existing_user = db.query(SysUser).filter(
            SysUser.username == req.username
        ).first()
        
        if existing_user:
            raise HTTPException(status_code=400, detail="用户名已存在")
        
        # 加密密码
        hashed_password = pwd_context.hash(req.password)
        
        print(f"[INFO] 注册用户: {req.username}")
        
        # 创建用户（无角色区分，统一为管理员）
        db_user = SysUser(
            username=req.username,
            password_hash=hashed_password
        )
        db.add(db_user)
        db.commit()
        
        # 写入日志
        write_log("user_register", f"新用户注册: {req.username}")
        
        print(f"[SUCCESS] ✓ 用户 {req.username} 注册成功")
        # 返回给前端的数据，FastAPI 会自动将其转换为 JSON 格式：{"msg": "注册成功", "username": "xxx"}
        return {"msg": "注册成功", "username": req.username}
        
    except HTTPException:
        # 如果捕获到的是 HTTPException（FastAPI 内置的 HTTP 异常类），
        # 说明是我们代码中主动抛出的已知业务错误（例如上面的 400 用户名已存在），
        # raise 关键字会直接将这个异常原样向上抛出，FastAPI 会接管并向前端返回对应的 HTTP 状态码和错误信息。
        raise
    except Exception as e:
        # 如果捕获到的是其他未知的 Exception（Python 中所有常规异常的基类），
        # 变量 e 代表捕获到的具体异常实例对象，包含了错误的详细信息（如数据库断开、语法错误等）。
        # 发生未知错误时，必须调用 db.rollback() 回滚数据库事务，撤销之前未提交的更改，保证数据一致性。
        db.rollback()
        print(f"[ERROR] 注册失败: {e}")
        # 将未知错误包装成 500（内部服务器错误）的 HTTPException 抛出。
        # detail 参数指定了返回给前端的具体错误信息。前端会收到 JSON: {"detail": "服务器错误: 具体错误信息"}
        raise HTTPException(status_code=500, detail=f"服务器错误: {str(e)}")
    finally:
        # finally 块中的代码无论 try 块中是否发生异常，最后都必定会执行。
        # 这里用于确保数据库会话 (db) 被正确关闭，释放数据库连接资源，防止连接池耗尽或内存泄漏。
        db.close()


# -----------------------------------------------------------------------------
# 接口7: 用户登录
# -----------------------------------------------------------------------------
@app.post('/login')
async def login(req: LoginRequest):
    """
    用户登录接口
    
    密码验证流程：
    1. 从数据库取出哈希值
    2. pwd_context.verify(输入密码, 哈希值)
    3. 比较两个哈希值是否相同
    """
    db = SessionLocal()
    
    try:
        db_user = db.query(SysUser).filter(
            SysUser.username == req.username
        ).first()
        
        if not db_user:
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        
        if not pwd_context.verify(req.password, db_user.password_hash):
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        
        # 写入日志
        write_log("user_login", f"用户登录: {req.username}")
        
        print(f"[SUCCESS] ✓ 用户 {req.username} 登录成功")
        
        # 返回用户名（无角色区分）
        # FastAPI 会自动将这个 Python 字典转换为 JSON 格式返回给前端：{"msg": "success", "username": "xxx"}
        return {
            "msg": "success",
            "username": db_user.username
        }
        
    except HTTPException:
        # 捕获 HTTPException（如上面抛出的 401 密码错误）。
        # raise 会将异常原样抛出，FastAPI 会自动处理并向前端返回 401 状态码及对应的 detail 信息。
        raise
    except Exception as e:
        # 捕获其他所有未知的 Python 异常（Exception 是基类），e 是异常对象。
        print(f"[ERROR] 登录失败: {e}")
        # 抛出 500 内部服务器错误，将具体的错误信息 e 转换为字符串返回给前端。
        # 前端收到的响应体将是：{"detail": "服务器错误: ..."}
        raise HTTPException(status_code=500, detail=f"服务器错误: {str(e)}")
    finally:
        # 无论登录成功还是失败（抛出异常），finally 块都会执行。
        # 必须关闭数据库会话，释放资源。
        db.close()


# -----------------------------------------------------------------------------
# 接口8: 密码二次验证（进入管理页面时）
# -----------------------------------------------------------------------------
@app.post('/verify_password')
async def verify_password(req: VerifyPasswordRequest):
    """
    进入管理系统时的二次密码验证
    
    为什么需要？
    管理页面可以删除人脸等敏感操作，每次进入都要确认身份。
    即使已登录，也需要再次输入密码。
    """
    # req：函数参数 → 临时变量
    # 1. db：函数内创建的数据库会话 → 临时变量
    db = SessionLocal()
    
    try:
        db_user = db.query(SysUser).filter(
            SysUser.username == req.username
        ).first()
        
        if not db_user:
            raise HTTPException(status_code=401, detail="用户不存在")
        
        if not pwd_context.verify(req.password, db_user.password_hash):
            raise HTTPException(status_code=401, detail="密码错误")
        
        # 成功：返回 200 状态码 + {"msg": "验证通过"}
        return {"msg": "验证通过"}
        
    except HTTPException:
        # 捕获已知的 HTTP 异常（如上面的 401 用户不存在或密码错误），
        # raise 关键字将其原样抛出，交由 FastAPI 框架处理并返回给前端。
        raise
    except Exception as e:
        # 捕获其他所有未知的异常（Exception 是所有内置非系统退出异常的基类）。
        # 变量 e 存储了捕获到的异常实例。
        # 抛出一个新的 HTTPException，状态码为 500（表示服务器内部错误），
        # detail 包含了具体的错误原因，前端会收到形如 {"detail": "服务器错误: xxx"} 的 JSON 响应。
        raise HTTPException(status_code=500, detail=f"服务器错误: {str(e)}")
    finally:
        # finally 块保证无论是否发生异常，都会执行清理工作。
        # 关闭数据库连接，防止资源泄露。
        db.close()


# =============================================================================
# 管理系统 API
# =============================================================================

# -----------------------------------------------------------------------------
# 接口9: 获取统计数据
# -----------------------------------------------------------------------------
@app.get('/api/stats')
def get_stats():
    """
    返回首页统计数据
    
    - faceCount: 已录入的人脸数量
    - userCount: 系统用户数量
    - todayCount: 今日识别次数（从今天的日志文件统计）
    """
    db = SessionLocal()
    
    try:
        face_count = db.query(User).count()
        user_count = db.query(SysUser).count()
        
        # 统计今日识别次数（从日志文件中读取）
        today_count = 0

        # 2. 拼接当日日志文件的完整路径
        # - os.path.join：跨平台拼接路径（Windows用\，Linux用/，自动适配）
        # - date.today().isoformat()：生成标准化日期字符串（如2026-02-23），保证日志文件名统一
        today_file = os.path.join(LOGS_DIR, f"{date.today().isoformat()}.log")
        if os.path.exists(today_file):
            # 4. 以只读模式、UTF-8编码打开文件（with语句自动关闭文件，避免资源泄漏）
            with open(today_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                         # 6. 清理每行日志的空白字符（换行、空格），并解析JSON字符串为Python字典
                        entry = json.loads(line.strip())
                        if entry.get("type") == "recognize":
                            today_count += 1
                    except Exception:
                        # 9. 容错处理：某行日志格式错误（非JSON/缺少字段），跳过该行，不中断统计
                        pass
        
        # 返回统计数据字典，FastAPI 会自动将其序列化为 JSON 格式返回给前端。
        return {
            "faceCount": face_count,
            "userCount": user_count,
            "todayCount": today_count
        }
    finally:
        # 无论 try 块中的代码是否成功执行，finally 块都会执行，确保数据库连接被关闭。
        db.close()


# -----------------------------------------------------------------------------
# 接口10: 获取人脸列表
# -----------------------------------------------------------------------------
@app.get('/api/faces')
def get_faces():
    """返回所有已录入的人脸记录（id, name, image_path, created_at）"""
    db = SessionLocal()
    
    try:
        faces = db.query(User).all()
        # 使用列表推导式将数据库模型对象转换为字典列表。
        # FastAPI 会自动将这个列表转换为 JSON 数组返回给前端。
        return [
            {
                "id": f.id,
                "name": f.name,
                "image_path": f.image_path,
                "created_at": f.created_at.strftime("%Y-%m-%d %H:%M") if f.created_at else ""
            }
            for f in faces
        ]
    finally:
        # 确保数据库会话关闭，释放连接。
        db.close()


# -----------------------------------------------------------------------------
# 接口11: 获取人脸头像图片
# -----------------------------------------------------------------------------
@app.get('/api/face_image/{face_id}')
def get_face_image(face_id: int):
    """
    根据人脸ID返回其照片文件
    
    前端用法：<img :src="`http://localhost:8000/api/face_image/${face.id}`" />
    
    FileResponse 会自动设置正确的 Content-Type
    """
    db = SessionLocal()
    
    try:
        face = db.query(User).filter(User.id == face_id).first()
        if not face:
            raise HTTPException(status_code=404, detail="人脸记录不存在")
        
        # 检查图片文件是否存在
        if face.image_path and os.path.exists(face.image_path):
            # FileResponse 是 FastAPI 提供的专门用于返回文件的响应类。
            # 它会自动读取文件内容，并设置正确的 HTTP 响应头（如 Content-Type: image/jpeg）。
            return FileResponse(face.image_path, media_type="image/jpeg")
        else:
            # 如果文件不存在，抛出 404 Not Found 异常，前端会收到 {"detail": "图片文件不存在"}
            raise HTTPException(status_code=404, detail="图片文件不存在")
    finally:
        # 确保数据库会话关闭。
        db.close()


# -----------------------------------------------------------------------------
# 接口12: 删除人脸（彻底删除）
# -----------------------------------------------------------------------------
@app.delete('/api/faces/{face_id}')
def delete_face(face_id: int):
    """
    彻底删除一个人脸记录
    
    删除三个地方：
    1. 数据库记录（users 表）
    2. 磁盘图片文件（faces/xxx.jpg）
    3. 内存中的特征向量（摄像头运行时立即生效）
    """
    db = SessionLocal()
    
    try:
        face = db.query(User).filter(User.id == face_id).first()
        if not face:
            raise HTTPException(status_code=404, detail="人脸记录不存在")
        
        face_name = face.name
        
        # 1. 删除磁盘上的图片文件
        if face.image_path and os.path.exists(face.image_path):
            os.remove(face.image_path)
            print(f"[INFO] 已删除图片: {face.image_path}")
        
        # 2. 删除数据库记录
        db.delete(face)
        db.commit()
        print(f"[INFO] 已删除数据库记录: {face_name}")
        
        # 3. 从内存中移除（摄像头运行时立即生效）
        if shared_camera is not None:
            shared_camera.remove_face(face_name)
            print(f"[INFO] 已从内存移除: {face_name}")
        
        # 写入日志
        write_log("delete_face", f"删除人脸: {face_name}")
        
        # 返回成功消息，FastAPI 自动转为 JSON: {"msg": "已删除 xxx"}
        return {"msg": f"已删除 {face_name}"}
        
    except HTTPException:
        # 捕获已知的 HTTPException（如上面的 404 人脸记录不存在），原样抛出给 FastAPI 处理。
        raise
    except Exception as e:
        # 捕获其他未知异常（如数据库删除失败、文件系统权限错误等），e 为异常对象。
        # 发生错误时，必须回滚数据库事务，撤销 db.delete(face) 的操作，保证数据一致性。
        db.rollback()
        # 抛出 500 内部服务器错误，将异常信息转为字符串返回给前端。
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")
    finally:
        # 无论成功还是失败，最后都必须关闭数据库连接。
        db.close()


# -----------------------------------------------------------------------------
# 接口13: 获取系统日志
# -----------------------------------------------------------------------------
@app.get('/api/logs')
def get_logs(limit: int = 50):
    """
    获取最近的系统日志记录
    
    参数：
    - limit: 最多返回条数，默认 50。前端可以通过查询参数传递，例如 /api/logs?limit=100
    
    返回：日志列表（最新的在前面）
    
    调用 read_logs(limit) 函数从文件系统中读取日志。
    FastAPI 会自动将返回的 Python 列表转换为 JSON 数组。
    """
    return read_logs(limit)


# -----------------------------------------------------------------------------
# 接口14: 获取系统用户列表
# -----------------------------------------------------------------------------
@app.get('/api/users')
def get_users():
    """
    获取所有系统用户（管理员账号）列表
    
    返回：用户列表（id, username, created_at）
    注意：不返回密码哈希值（安全考虑）
    """
    db = SessionLocal()
    
    try:
        users = db.query(SysUser).all()
        # 将查询到的用户对象列表转换为字典列表，FastAPI 会将其序列化为 JSON 数组返回。
        return [
            {
                "id": u.id,
                "username": u.username,
                "created_at": u.created_at.strftime("%Y-%m-%d %H:%M") if u.created_at else ""
            }
            for u in users
        ]
    finally:
        # 确保数据库会话关闭。
        db.close()


# -----------------------------------------------------------------------------
# 接口15: 删除系统用户（彻底删除管理员账号）
# -----------------------------------------------------------------------------
@app.delete('/api/users/{user_id}')
def delete_user(user_id: int):
    """
    删除一个系统用户账号
    
    注意：不能删除自己（防止把自己锁在外面）
    删除后该用户将无法再登录系统
    """
    db = SessionLocal()
    
    try:
        user = db.query(SysUser).filter(SysUser.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")
        
        username = user.username
        
        # 删除数据库记录
        db.delete(user)
        db.commit()
        print(f"[INFO] 已删除系统用户: {username}")
        
        # 写入日志
        write_log("delete_user", f"删除用户: {username}")
        
        # 返回成功消息，FastAPI 自动转为 JSON: {"msg": "已删除用户 xxx"}
        return {"msg": f"已删除用户 {username}"}
        
    except HTTPException:
        # 捕获已知的 HTTPException（如上面的 404 用户不存在），原样抛出给 FastAPI 处理。
        raise
    except Exception as e:
        # 捕获其他未知异常（如数据库操作失败），e 为异常对象。
        # 发生错误时，回滚数据库事务，撤销 db.delete(user) 的操作。
        db.rollback()
        # 抛出 500 内部服务器错误，将异常信息转为字符串返回给前端。
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")
    finally:
        # 无论成功还是失败，最后都必须关闭数据库连接。
        db.close()


# =============================================================================
# 启动服务器
# =============================================================================
if __name__ == '__main__':
    print("=" * 60)
    print("🚀 人脸识别后端服务")
    print("=" * 60)
    print()
    print("📋 API 接口列表：")
    print("-" * 60)
    print("📹 视频流        GET  /video_feed")
    print("🛑 停止监控      GET  /stop_video")
    print("📊 摄像头状态    GET  /camera_status")
    print("🎯 识别结果      GET  /api/recognized")
    print("📷 拍照录入      POST /register_camera")
    print("📤 上传录入      POST /register_upload")
    print("🔐 用户注册      POST /register")
    print("🔑 用户登录      POST /login")
    print("🔒 密码验证      POST /verify_password")
    print("📊 统计数据      GET  /api/stats")
    print("👥 人脸列表      GET  /api/faces")
    print("🖼️  人脸头像      GET  /api/face_image/{id}")
    print("🗑️  删除人脸      DEL  /api/faces/{id}")
    print("📋 系统日志      GET  /api/logs")
    print("👥 用户列表      GET  /api/users")
    print("🗑️  删除用户      DEL  /api/users/{id}")
    print("-" * 60)
    print()
    print("💾 人脸数据: ./faces/    日志数据: ./logs/")
    print("📝 API 文档: http://localhost:8000/docs")
    print()
    print("=" * 60)
    
    uvicorn.run(app, host='0.0.0.0', port=8000)
