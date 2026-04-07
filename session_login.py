#!/usr/bin/env python3
"""
Telegram 登录验证码处理脚本
- 发送验证码到指定手机号
- 验证用户输入的验证码
- 支持2FA密码验证
- 可以被PHP调用
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from telethon import TelegramClient

# 添加当前目录到Python路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from env_config import env_config
from proxy_manager import get_proxy_for_session, init_proxy_manager
from client_factory import create_telegram_client
from auth_service import login_with_code
from proxy_utils import get_proxy_host
from session_repository import update_login_ip

# 配置日志
logging.basicConfig(
    level=getattr(logging, env_config.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 隐藏 Telethon 库的连接信息
logging.getLogger('telethon').setLevel(logging.WARNING)
logging.getLogger('telethon.network').setLevel(logging.WARNING)
logging.getLogger('telethon.network.mtprotosender').setLevel(logging.WARNING)

class SessionLogin:
    """Telegram登录验证码处理器"""
    
    def __init__(self):
        self.sessions_dir = Path(env_config.session_directory)
        self.sessions_dir.mkdir(exist_ok=True)
        
        # 初始化数据库客户端（如果启用代理）
        self.db = None
        # 记录每个 session 实际用于连接的代理
        self._session_proxy: dict[str, dict] = {}
        logger.info(f"env_config.enable_proxy: {env_config.enable_proxy}")
        if env_config.enable_proxy:
            try:
                # 统一改用全局 database_manager（MySQL）
                from database_manager import database_manager
                self.db = database_manager
                # 初始化全局代理管理器（必须）
                try:
                    init_proxy_manager(database_manager=self.db)
                except Exception as e:
                    logger.debug(f"初始化代理管理器失败，继续直连策略: {e}")
            except Exception as e:
                logger.warning(f"初始化数据库管理器失败，代理绑定功能将不可用: {e}")
                self.db = None
    
    def create_client(self, session_id: str, api_id: str, api_hash: str) -> TelegramClient:
        """创建Telegram客户端"""
        try:
            session_filename = session_id if str(session_id).endswith('.session') else f"{session_id}.session"
            session_path = self.sessions_dir / session_filename
            telephone = session_id.replace('.session', '')
            client, proxy = create_telegram_client(
                session_path=session_path,
                session_id=session_id,
                api_id=api_id,
                api_hash=api_hash,
                enable_proxy=env_config.enable_proxy,
                retry_attempts=env_config.retry_attempts,
                connection_timeout=env_config.connection_timeout,
                retry_delay=env_config.retry_delay,
                proxy_getter=get_proxy_for_session,
                proxy_lookup_id=telephone,
                logger=logger,
            )
            if proxy is not None:
                self._session_proxy[session_id] = proxy
            else:
                self._session_proxy.pop(session_id, None)
            return client
        except Exception:
            raise
    
    async def send_verification_code(self, session_id: str, phone_number: str, api_id: str, api_hash: str) -> dict:
        """发送验证码到指定手机号"""
        client = None
        try:

            
            # 创建客户端
            client = self.create_client(session_id, api_id, api_hash)
            
            # 连接
            await client.connect()
            
            # 检查是否已授权
            if await client.is_user_authorized():
                user = await client.get_me()
                return {
                    'success': True,
                    'message': '会话已存在且已授权',
                    'user_info': {
                        'first_name': user.first_name or '',
                        'last_name': user.last_name or '',
                        'username': user.username or '',
                        'phone': user.phone or phone_number
                    },
                    'phone_code_hash': None,
                    'need_verification': False
                }
            
            # 发送验证码
            sent_code = await client.send_code_request(
                phone_number,
                force_sms=False
            )
            
            return {
                'success': True,
                'message': '验证码发送成功',
                'phone_code_hash': sent_code.phone_code_hash,
                'need_verification': True,
                'user_info': None
            }
            
        except Exception as e:
            error_msg = f"发送验证码失败: {e}"
            return {
                'success': False,
                'message': error_msg,
                'phone_code_hash': None,
                'need_verification': False,
                'user_info': None
            }
        finally:
            if client:
                await client.disconnect()
    
    async def verify_code(self, session_id: str, phone_number: str, api_id: str, api_hash: str, 
                         phone_code_hash: str, verification_code: str, two_fa_password: str = None) -> dict:
        """验证验证码并完成登录"""
        client = None
        try:
            
            # 创建客户端
            client = self.create_client(session_id, api_id, api_hash)
            
            # 从创建阶段拿到实际用于该 session 的代理
            current_proxy = self._session_proxy.get(session_id)
            # 连接
            await client.connect()
            login_result = await login_with_code(
                client,
                phone_number=phone_number,
                verification_code=verification_code,
                phone_code_hash=phone_code_hash,
                two_fa_password=two_fa_password,
            )
            if not login_result.get("success"):
                resp = {
                    "success": False,
                    "message": login_result.get("message", "登录失败"),
                    "user_info": None,
                }
                if login_result.get("need_2fa"):
                    resp["need_2fa"] = True
                return resp

            user = login_result["user"]
            # 登录成功后，绑定代理IP到账户（使用实际连接代理）
            if current_proxy and self.db:
                try:
                    self._bind_proxy_to_session(session_id, current_proxy)
                except Exception as e:
                    logger.debug(f"登录后绑定代理IP失败（不影响登录结果）: {e}")

            proxy_host = self._get_proxy_host(current_proxy)
            return {
                "success": True,
                "message": login_result.get("message", "登录成功"),
                "login_ip": proxy_host,
                "user_info": {
                    "first_name": user.first_name or "",
                    "last_name": user.last_name or "",
                    "username": user.username or "",
                    "phone": user.phone or phone_number,
                },
            }
                    
        except Exception as e:
            error_msg = f"验证验证码失败: {e}"
            return {
                'success': False,
                'message': error_msg,
                'user_info': None
            }
        finally:
            if client:
                await client.disconnect()
    


    def _bind_proxy_to_session(self, session_id: str, proxy):
        """绑定代理IP到会话账户"""
        try:
            if not self.db or not proxy:
                return
            
            # 从session_id中提取telephone（去掉.session后缀）
            telephone = session_id.replace('.session', '')
            proxy_host = get_proxy_host(proxy)
            
            if not proxy_host or proxy_host == '127.0.0.1':
                return
            
            update_login_ip(self.db, telephone=telephone, proxy_host=proxy_host)
        except Exception as e:
            logger.debug(f"绑定代理IP时发生异常（已忽略）: {e}")
    
    def _get_proxy_host(self, proxy):
        """从不同格式的代理对象中获取主机地址"""
        return get_proxy_host(proxy)

async def main():
    """主函数 - 命令行接口"""
    if len(sys.argv) < 3:
        print("用法: python session_login.py <action> <session_id> [phone_number] [verification_code] [phone_code_hash] [two_fa_password]")
        print("action: send_code 或 verify_code")
        print("示例: python session_login.py send_code my_session +8613800138000")
        print("示例: python session_login.py verify_code my_session +8613800138000 123456 abc123def")
        return
    
    action = sys.argv[1]
    session_id = sys.argv[2]
    
    # 检查环境配置
    try:
        errors = env_config.validate_config()
        if errors:
            print("❌ 环境配置错误:")
            for error in errors:
                print(f"  - {error}")
            print("\n请检查 .env 文件配置")
            return
    except Exception as e:
        print(f"❌ 环境配置检查失败: {e}")
        return
    
    # 从.env文件获取API配置
    api_id = env_config.api_id
    api_hash = env_config.api_hash
    
    if not api_id or not api_hash:
        print("❌ 环境配置错误: API_ID 或 API_HASH 未设置")
        return
    
    login = SessionLogin()
    
    if action == "send_code":
        if len(sys.argv) < 4:
            print("❌ 发送验证码需要提供手机号")
            return
        
        phone_number = sys.argv[3]
        result = await login.send_verification_code(session_id, phone_number, api_id, api_hash)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        
    elif action == "verify_code":
        if len(sys.argv) < 6:
            print("❌ 验证验证码需要提供手机号、验证码和phone_code_hash")
            return
        
        phone_number = sys.argv[3]
        verification_code = sys.argv[4]
        phone_code_hash = sys.argv[5]
        two_fa_password = sys.argv[6] if len(sys.argv) > 6 else None
        
        result = await login.verify_code(
            session_id, phone_number, api_id, api_hash, 
            phone_code_hash, verification_code, two_fa_password
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        
    else:
        print(f"❌ 不支持的操作: {action}")

if __name__ == "__main__":
    # 兼容 Python 3.6+
    try:
        # 检查 Python 版本
        import sys
        if sys.version_info >= (3, 7):
            # Python 3.7+ 使用 asyncio.run()
            asyncio.run(main())
        else:
            # Python 3.6 使用事件循环
            loop = asyncio.get_event_loop()
            try:
                loop.run_until_complete(main())
            finally:
                loop.close()
    except Exception as e:
        print(f"❌ 程序启动失败: {e}")
        sys.exit(1)
