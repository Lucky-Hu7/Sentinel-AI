# database.py
# =============================================================================
# 数据库配置与模型定义
#
# 本文件负责：
# 1. 连接 MySQL 数据库
# 2. 定义数据表结构（ORM 模型）
# 3. 提供数据库初始化函数
#
# 使用 SQLAlchemy ORM 框架：
# - 把数据库的表映射成 Python 的类
# - 把表中的行映射成类的实例（对象）
# - 用 Python 代码代替 SQL 语句操作数据库
# =============================================================================

import os
from dotenv import load_dotenv

from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from urllib.parse import quote_plus
from datetime import datetime

# 加载项目根目录下的 .env 文件（如果存在）
load_dotenv()


# =============================================================================
# 1. 数据库连接配置
# =============================================================================
# 连接格式: mysql+pymysql://用户名:密码@地址:端口/数据库名?charset=utf8mb4
#
# 通过 .env 文件或系统环境变量获取数据库配置
# quote_plus() 会把密码中的特殊字符（如 @）转义成 URL 安全格式

DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '3306')
DB_NAME = os.getenv('DB_NAME', 'face_db')

# 安全检查：如果关键变量为空，给出明确提示
if not DB_PASSWORD:
    print("[WARNING] ⚠️ 未检测到 DB_PASSWORD 环境变量！请在项目根目录创建 .env 文件并配置数据库密码。")

encoded_password = quote_plus(DB_PASSWORD)
SQLALCHEMY_DATABASE_URL = (
    f"mysql+pymysql://{DB_USER}:{encoded_password}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
)

# 创建数据库引擎
# echo=True: 在控制台打印所有执行的 SQL 语句（方便学习调试）
engine = create_engine(SQLALCHEMY_DATABASE_URL, echo=True)

# 创建会话工厂
# autocommit=False: 不自动提交，需要手动 commit()
# autoflush=False: 不自动刷新，需要手动 flush()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 创建 ORM 基类（所有表模型都要继承它）
Base = declarative_base()


# =============================================================================
# 2. 人脸用户表 - 存储被识别的人的信息
# =============================================================================
class User(Base):
    """
    人脸用户表 - 对应 MySQL 中的 users 表
    
    存储的是"被摄像头识别的人"的数据：
    - 人脸照片路径
    - 人脸特征向量（128维数字，转成JSON字符串存储）
    """
    __tablename__ = "users"

    # Integer字段类型：整型（数据库中对应INT）
    # primary_key标记为主键（唯一、非空、自增，核心标识）
    # index为该字段创建索引（加速主键查询，比如按ID查人脸）
    # 字段注释（comment）会显示在数据库表结构中，方便理解字段用途

    id = Column(Integer, primary_key=True, index=True, comment="主键ID")

     # 字段类型：字符串，最大长度50
    name = Column(String(50), index=True, comment="姓名")
    image_path = Column(String(200), comment="图片路径，如 faces/张三.jpg")
    face_encoding = Column(Text, comment="人脸特征向量(JSON字符串)")

    # 字段类型：日期时间类型（数据库中对应DATETIME）
    created_at = Column(DateTime, default=datetime.now, comment="录入时间")



# =============================================================================
# 3. 系统用户表 - 存储登录系统的管理员账号
# =============================================================================
class SysUser(Base):
    """
    系统用户表 - 对应 MySQL 中的 sys_users 表
    
    存储的是"使用这个系统的人"的数据（管理员）：
    - 账号密码（密码存哈希值，不存明文）
    
    和 User 表的区别：
    - User: 被摄像头拍到的人（有人脸照片和特征）
    - SysUser: 登录系统的管理员（有账号密码）
    """
    __tablename__ = "sys_users"

    id = Column(Integer, primary_key=True, index=True, comment="主键ID")
    
    # unique=True: 用户名不允许重复
    username = Column(String(50), unique=True, index=True, comment="用户名(唯一)")
    
    # ⚠️ 存的是哈希值，不是明文密码！
    # 即使数据库泄露，黑客也拿不到真实密码
    password_hash = Column(String(200), comment="密码哈希值")
    
    created_at = Column(DateTime, default=datetime.now, comment="注册时间")


# =============================================================================
# 4. 初始化数据库
# =============================================================================
def init_db():
    """
    创建所有数据表（如果不存在的话）
    
    Base.metadata.create_all() 会检查所有继承了 Base 的模型类，
    如果对应的表不存在就创建，已存在则跳过。
    """
    Base.metadata.create_all(bind=engine)
    print("[INFO] ✓ 数据库表创建/检查完成 (users, sys_users)")