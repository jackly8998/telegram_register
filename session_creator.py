#!/usr/bin/env python3
"""
交互式 Session 创建工具
- 手动输入手机号与验证码，生成并保存 Telegram 会话文件到 sessions/ 目录
- 支持 2FA 密码
- 使用 .env 中的 TELEGRAM_API_ID / TELEGRAM_API_HASH / SESSIONS_DIR
"""

import asyncio
import logging
from pathlib import Path
from telethon import TelegramClient

from env_config import env_config
from proxy_manager import get_proxy_for_session
from client_factory import create_telegram_client
from auth_service import login_with_code

# 配置日志
logging.basicConfig(
    level=getattr(logging, env_config.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class SessionCreator:
    """Telegram会话创建器"""
    
    def __init__(self):
        self.sessions_dir = Path(env_config.session_directory)
        self.sessions_dir.mkdir(exist_ok=True)
    
    def create_client(self, session_id: str, api_id: str, api_hash: str) -> TelegramClient:
        """创建Telegram客户端"""
        try:
            session_path = self.sessions_dir / f"{session_id}.session"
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
                logger=logger,
                on_proxy_status=print,
            )
            if not proxy:
                print(f"🌐 Session {session_id} 使用直连模式")
            
            return client
        except Exception as e:
            logger.error(f"创建客户端失败 {session_id}: {e}")
            raise
    
    async def create_session(self, session_id: str, phone_number: str, api_id: str, api_hash: str) -> bool:
        """创建新的Telegram会话"""
        client = None
        try:
            print(f"\n🔧 开始创建会话: {session_id}")
            print(f"📱 手机号: {phone_number}")
            
            # 创建客户端
            client = self.create_client(session_id, api_id, api_hash)
            
            # 连接并检查是否已授权
            await client.connect()
            
            if await client.is_user_authorized():
                print(f"✅ 会话 {session_id} 已存在且已授权")
                user = await client.get_me()
                print(f"👤 用户: {user.first_name} {user.last_name or ''} (@{user.username or '无用户名'})")
                return True
            
            # 发送验证码
            print("📤 发送验证码...")
            
            sent_code = await client.send_code_request(
                phone_number,
                force_sms=False
            )
            
            print("✅ 验证码已发送")
            
            # 获取验证码
            code = input(f"📝 请输入发送到 {phone_number} 的验证码: ").strip()
            
            if not code:
                print("❌ 验证码不能为空")
                return False
            
            login_result = await login_with_code(
                client,
                phone_number=phone_number,
                verification_code=code,
                phone_code_hash=sent_code.phone_code_hash,
                two_fa_password=None,
            )
            if not login_result.get("success") and login_result.get("need_2fa"):
                print("🔐 需要两步验证密码")
                password = input("请输入两步验证密码: ").strip()
                if not password:
                    print("❌ 两步验证密码不能为空")
                    return False
                login_result = await login_with_code(
                    client,
                    phone_number=phone_number,
                    verification_code=code,
                    phone_code_hash=sent_code.phone_code_hash,
                    two_fa_password=password,
                )

            if not login_result.get("success"):
                print(f"❌ {login_result.get('message', '登录失败')}")
                return False

            user = login_result["user"]
            print(f"✅ 会话 {session_id} 创建成功")
            print(f"👤 用户: {user.first_name} {user.last_name or ''} (@{user.username or '无用户名'})")
            return True
                    
        except Exception as e:
            print(f"❌ 创建会话失败: {e}")
            logger.error(f"创建会话 {session_id} 失败: {e}")
            return False
            
        finally:
            if client:
                await client.disconnect()
    
    def validate_input(self, session_id: str, phone_number: str) -> list:
        """验证输入参数"""
        errors = []
        
        if not session_id:
            errors.append("会话ID不能为空")
        elif not session_id.replace('_', '').replace('-', '').isalnum():
            errors.append("会话ID只能包含字母、数字、下划线和连字符")
        
        if not phone_number:
            errors.append("手机号不能为空")
        elif not phone_number.startswith('+'):
            errors.append("手机号必须以+开头")
        
        return errors
    
    def check_existing_session(self, session_id: str) -> bool:
        """检查会话是否已存在"""
        session_file = self.sessions_dir / f"{session_id}.session"
        return session_file.exists()
    
    def list_existing_sessions(self) -> list:
        """列出所有已存在的会话"""
        sessions = []
        for session_file in self.sessions_dir.glob("*.session"):
            sessions.append(session_file.stem)
        return sorted(sessions)

async def main():
    """主函数"""
    creator = SessionCreator()
    
    print("🚀 Telegram会话创建器")
    print("=" * 50)
    
    # 检查现有会话
    existing_sessions = creator.list_existing_sessions()
    if existing_sessions:
        print(f"\n📋 现有会话 ({len(existing_sessions)} 个):")
        for session in existing_sessions:
            print(f"  - {session}")
        print()
    
    # 从.env文件获取API配置
    api_id = env_config.api_id
    api_hash = env_config.api_hash
    
    if not api_id or not api_hash:
        print("❌ 环境配置错误:")
        if not api_id:
            print("  - API_ID 未在.env文件中设置")
        if not api_hash:
            print("  - API_HASH 未在.env文件中设置")
        print("\n请在.env文件中设置正确的API_ID和API_HASH")
        return
    
    print(f"📋 从.env文件获取的配置:")
    print(f"  API ID: {api_id}")
    print(f"  API Hash: {api_hash[:8]}...{api_hash[-8:]}")
    print()
    
    # 获取用户输入
    print("请输入会话信息:")
    session_id = input("会话ID (例如: my_session): ").strip()
    phone_number = input("手机号 (例如: +8613800138000): ").strip()
    
    # 验证输入
    errors = creator.validate_input(session_id, phone_number)
    if errors:
        print("\n❌ 输入验证失败:")
        for error in errors:
            print(f"  - {error}")
        return
    
    # 检查会话是否已存在
    if creator.check_existing_session(session_id):
        print(f"\n⚠️  会话 {session_id} 已存在")
        overwrite = input("是否覆盖现有会话? (y/N): ").strip().lower()
        if overwrite != 'y':
            print("❌ 已取消创建")
            return
    
    # 创建会话
    print(f"\n🔄 开始创建会话...")
    success = await creator.create_session(session_id, phone_number, api_id, api_hash)
    
    if success:
        print(f"\n✅ 会话 {session_id} 创建成功!")
        print(f"📁 会话文件位置: {creator.sessions_dir / f'{session_id}.session'}")
    else:
        print(f"\n❌ 会话 {session_id} 创建失败")

if __name__ == "__main__":
    # 检查环境配置
    errors = env_config.validate_config()
    if errors:
        print("❌ 环境配置错误:")
        for error in errors:
            print(f"  - {error}")
        print("\n请检查 .env 文件配置")
        exit(1)
    
    # 运行主函数
    asyncio.run(main())
