"""
Session管理器 - 负责Telegram客户端的登录、连接管理和状态维护
"""

import asyncio
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass
from telethon import TelegramClient
from telethon.errors import (
    AuthKeyUnregisteredError, FloodWaitError, PhoneCodeInvalidError,
    SessionRevokedError, PeerFloodError, PhoneNumberInvalidError
)
from proxy_manager import get_proxy_for_session, init_proxy_manager
from client_factory import create_telegram_client
from auth_service import login_with_code
from proxy_utils import get_proxy_host
from session_repository import update_login_ip

from env_config import env_config

# 配置日志
logging.basicConfig(
    level=getattr(logging, env_config.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(env_config.log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class SessionStatus:
    """会话状态数据类"""
    session_id: str
    is_connected: bool
    is_authorized: bool
    last_activity: datetime
    error_count: int
    last_error: Optional[str] = None
    phone_number: Optional[str] = None

class SessionManager:
    """Telegram会话管理器"""
    
    def __init__(self, database_manager=None):
        self.clients = {}
        self.database_manager = database_manager
        self.session_status: Dict[str, SessionStatus] = {}
        self.sessions_dir = Path("sessions")
        
        # 初始化代理管理器
        if database_manager:
            init_proxy_manager(database_manager=database_manager)

    def create_client(self, session_id: str, api_id: str, api_hash: str) -> TelegramClient:
        """创建Telegram客户端"""
        try:
            session_path = self.sessions_dir / f"{session_id}.session"
            client, _ = create_telegram_client(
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
            )
            return client
        except Exception as e:
            logger.error(f"创建客户端失败 {session_id}: {e}")
            raise
    
    async def login_session(self, session_id: str, phone_number: str, api_id: str, api_hash: str) -> bool:
        """登录会话"""
        client = None
        try:
            client = self.create_client(session_id, api_id, api_hash)
            
            # 检查是否已经授权
            if await client.is_user_authorized():
                logger.info(f"会话 {session_id} 已授权")
                self.clients[session_id] = client
                self._update_session_status(session_id, True, True)
                return True
            
            # 发送验证码
            await client.connect()
            sent_code = await client.send_code_request(phone_number)
            
            # 获取验证码
            code = input(f"请输入发送到 {phone_number} 的验证码: ")
            login_result = await login_with_code(
                client,
                phone_number=phone_number,
                verification_code=code,
                phone_code_hash=sent_code.phone_code_hash,
                two_fa_password=None,
            )
            if not login_result.get("success") and login_result.get("need_2fa"):
                password = input("请输入两步验证密码: ")
                login_result = await login_with_code(
                    client,
                    phone_number=phone_number,
                    verification_code=code,
                    phone_code_hash=sent_code.phone_code_hash,
                    two_fa_password=password,
                )

            if login_result.get("success"):
                logger.info(f"会话 {session_id} 登录成功")
                self.clients[session_id] = client
                self._update_session_status(session_id, True, True)
                self._save_session_to_db(session_id, phone_number, api_id, api_hash)
                return True

            err = login_result.get("message", "登录失败")
            logger.error(f"会话 {session_id} 登录失败: {err}")
            self._update_session_status(session_id, False, False, err)
            return False
                    
        except Exception as e:
            logger.error(f"登录会话 {session_id} 失败: {e}")
            self._update_session_status(session_id, False, False, str(e))
            return False
        finally:
            if client and session_id not in self.clients:
                await client.disconnect()
    
    def _save_session_to_db(self, session_id: str, phone_number: str, api_id: str, api_hash: str):
        """保存会话信息到数据库"""
        if not self.database_manager:
            logger.warning("数据库管理器未初始化，跳过保存会话信息")
            return
            
        try:
            # 使用MySQL的INSERT ... ON DUPLICATE KEY UPDATE语法
            sql = '''
                INSERT INTO telegram_sessions 
                (telephone, username, last_used, error_count)
                VALUES (%s, %s, %s, 0)
                ON DUPLICATE KEY UPDATE
                username = VALUES(username),
                last_used = VALUES(last_used),
                error_count = 0
            '''
            self.database_manager.execute_update(sql, (session_id, phone_number, datetime.now()))
        except Exception as e:
            logger.error(f"保存会话到数据库失败: {e}")
    
    def _update_session_status(self, session_id: str, is_connected: bool, is_authorized: bool, error: Optional[str] = None):
        """更新会话状态"""
        now = datetime.now()
        if session_id in self.session_status:
            status = self.session_status[session_id]
            status.is_connected = is_connected
            status.is_authorized = is_authorized
            status.last_activity = now
            if error:
                status.error_count += 1
                status.last_error = error
        else:
            self.session_status[session_id] = SessionStatus(
                session_id=session_id,
                is_connected=is_connected,
                is_authorized=is_authorized,
                last_activity=now,
                error_count=1 if error else 0,
                last_error=error
            )
    
    async def get_client(self, session_id: str) -> Optional[TelegramClient]:
        """获取客户端实例"""
        if session_id in self.clients:
            client = self.clients[session_id]
            if client.is_connected():
                return client
        
        # 尝试重新连接
        try:
            client = self.create_client(session_id, env_config.api_id, env_config.api_hash)
            await client.connect()
            if await client.is_user_authorized():
                self.clients[session_id] = client
                self._update_session_status(session_id, True, True)
                # 连接成功，更新数据库状态为1
                self._update_telegram_session_status(session_id, 1, "连接成功")
                
                # 更新代理IP绑定
                self._update_proxy_ip_binding(session_id)
                
                return client
        except PeerFloodError as e:
            logger.error(f"会话 {session_id} 遇到PeerFlood错误: {e}")
            self._update_session_status(session_id, False, False, str(e))
            # PeerFlood错误，更新数据库状态为2
            self._update_telegram_session_status(session_id, 2, f"PeerFlood: {e}")
        except FloodWaitError as e:
            logger.error(f"会话 {session_id} 遇到FloodWait错误，需要等待 {e.seconds} 秒: {e}")
            self._update_session_status(session_id, False, False, str(e))
            # FloodWait错误，更新数据库状态为3
            self._update_telegram_session_status(session_id, 3, f"FloodWait: {e.seconds}秒")
        except (AuthKeyUnregisteredError, SessionRevokedError) as e:
            logger.error(f"会话 {session_id} 认证失败: {e}")
            self._update_session_status(session_id, False, False, str(e))
            # 认证失败，更新数据库状态为0（禁用）
            self._update_telegram_session_status(session_id, 0, f"认证失败: {e}")
        except (PhoneCodeInvalidError, PhoneNumberInvalidError) as e:
            logger.error(f"会话 {session_id} 手机号相关错误: {e}")
            self._update_session_status(session_id, False, False, str(e))
            # 手机号错误，更新数据库状态为0（禁用）
            self._update_telegram_session_status(session_id, 0, f"手机号错误: {e}")
        except Exception as e:
            logger.error(f"重新连接会话 {session_id} 失败: {e}")
            self._update_session_status(session_id, False, False, str(e))
            # 其他错误，保持原状态或设置为0
            self._update_telegram_session_status(session_id, 0, f"连接失败: {e}")
        
        return None
    
    def _update_proxy_ip_binding(self, session_name: str):
        """更新代理IP绑定到数据库"""
        try:
            # 获取该会话的代理配置
            proxy_config = get_proxy_for_session(session_name)
            
            if self.database_manager:
                if proxy_config:
                    proxy_host = get_proxy_host(proxy_config)
                    update_login_ip(self.database_manager, telephone=session_name, proxy_host=proxy_host)
                    logger.info(f"已将会话 {session_name} 绑定到代理IP: {proxy_host}")
                else:
                    update_login_ip(self.database_manager, telephone=session_name, proxy_host="127.0.0.1")
                    logger.info(f"已将会话 {session_name} 设置为直连模式 (127.0.0.1)")
                    
        except Exception as e:
            logger.error(f"更新会话 {session_name} 的代理IP绑定失败: {e}")
    
    async def disconnect_session(self, session_id: str):
        """断开会话连接"""
        if session_id in self.clients:
            try:
                await self.clients[session_id].disconnect()
                del self.clients[session_id]
                self._update_session_status(session_id, False, False)
                logger.info(f"会话 {session_id} 已断开")
            except Exception as e:
                logger.error(f"断开会话 {session_id} 失败: {e}")
    
    async def disconnect_all(self):
        """断开所有会话"""
        for session_id in list(self.clients.keys()):
            await self.disconnect_session(session_id)
    
    def get_session_status(self, session_id: str) -> Optional[SessionStatus]:
        """获取会话状态"""
        return self.session_status.get(session_id)
    
    def get_all_sessions(self) -> List[str]:
        """获取所有会话ID"""
        if not self.database_manager:
            logger.warning("数据库管理器未初始化，返回空列表")
            return []
            
        try:
            sql = 'SELECT telephone FROM telegram_sessions WHERE status = 1'
            results = self.database_manager.execute_query(sql)
            return [row['telephone'] for row in results] if results else []
        except Exception as e:
            logger.error(f"获取会话列表失败: {e}")
            return []
    
    def get_active_sessions(self) -> List[str]:
        """获取当前活跃的会话ID列表"""
        return list(self.clients.keys())
    
    async def start_session(self, session_id: str) -> bool:
        """启动单个会话"""
        try:
            client = await self.get_client(session_id)
            if client:
                logger.info(f"会话 {session_id} 启动成功")
                # 更新数据库中的is_login状态
                self._update_session_login_status(session_id, 1)
                return True
            else:
                logger.warning(f"会话 {session_id} 启动失败")
                # 更新数据库中的is_login状态为0
                self._update_session_login_status(session_id, 0)
                return False
        except Exception as e:
            logger.error(f"启动会话 {session_id} 时出错: {e}")
            # 更新数据库中的is_login状态为0
            self._update_session_login_status(session_id, 0)
            # 更新telegram_sessions状态为0（禁用）
            self._update_telegram_session_status(session_id, 0, f"启动失败: {e}")
            return False
    
    async def start_all_sessions(self) -> List[str]:
        """启动所有会话 - 从数据库获取status=1的手机号码，匹配session文件"""
        active_sessions = []
        
        try:
            # 从数据库获取status=1的手机号码
            if not self.database_manager:
                logger.error("数据库连接不可用")
                return []
            
            # 查询可用会话：session启用 + 绑定了有效目标群（group_id>0 且对应 t_invite_group.status=1）
            sql = (
                "SELECT s.telephone,s.invite_status,s.flood_time FROM telegram_sessions s "
                "JOIN t_invite_group g ON g.id = s.group_id "
                "WHERE s.status = 1 AND s.group_id > 0 AND g.status = 1"
            )
            results = self.database_manager.execute_query(sql)
            
            if not results:
                logger.warning("数据库中没有找到status=1的会话")
                return []
            
            logger.info(f"从数据库找到 {len(results)} 个可用会话（已绑定有效目标群）")
            
            # 遍历每个手机号码，查找对应的session文件
            for row in results:
                telephone = row.get('telephone', '').strip()
                if not telephone:
                    continue
                logger.info(f"当前时间: {time.time()}, 上次flood时间: {row.get('flood_time')}, 是否允许启动: {row.get('invite_status') == 2 and row.get('flood_time')+1800 <= time.time()}")
                # 冷却期内则跳过
                if row.get('invite_status') == 2 and row.get('flood_time')+1800 > time.time():  # 1800秒 = 30分钟
                    continue
                # 冷却结束：自动恢复 invite_status=1
                if row.get('invite_status') == 2:
                    try:
                        if self.database_manager:
                            self.database_manager.execute_update(
                                "UPDATE telegram_sessions SET invite_status = 1, flood_time = 0 WHERE telephone = %s",
                                (telephone,)
                            )
                            logger.info(f"已恢复会话 {telephone} 的 invite_status=1（冷却结束）")
                    except Exception as _inv_rest_e:
                        logger.warning(f"恢复 invite_status 失败 {telephone}: {_inv_rest_e}")
                # 查找对应的session文件
                session_file = self.sessions_dir / f"{telephone}.session"
                
                if session_file.exists():
                    logger.info(f"📱 检查会话 {telephone} - session文件存在")
                    try:
                        # 尝试启动会话
                        client = await self.get_client(telephone)
                        if client:
                            # 检查连接状态
                            is_connected = client.is_connected()
                            
                            # 检查账户状态
                            account_status = await self._check_account_status(client, telephone)
                            
                            status_code = self._get_status_code(account_status)
                            
                            if account_status == "normal":
                                logger.info(f"✅ 会话 {telephone} 启动成功 - 连接状态: {is_connected}, 账户状态: 正常 (status={status_code})")
                                active_sessions.append(telephone)
                                # 更新数据库中的is_login状态
                                self._update_session_login_status(telephone, 1)
                            else:
                                logger.warning(f"⚠️  会话 {telephone} 连接成功但账户状态异常: {account_status} (status={status_code})")
                                # 更新数据库状态
                                self._update_telegram_session_status(telephone, status_code, f"账户状态异常: {account_status}")
                        else:
                            logger.warning(f"❌ 会话 {telephone} 启动失败 - 客户端创建失败")
                            # 更新数据库中的is_login状态为0
                            self._update_session_login_status(telephone, 0)
                    except Exception as e:
                        logger.error(f"❌ 会话 {telephone} 启动异常: {e}")
                        # 更新数据库中的is_login状态为0
                        self._update_session_login_status(telephone, 0)
                        # 更新telegram_sessions状态为0（禁用）
                        self._update_telegram_session_status(telephone, 0, f"启动异常: {e}")
                else:
                    logger.warning(f"⚠️  会话 {telephone} - session文件不存在: {session_file}")
                    # 更新数据库中的is_login状态为0
                    self._update_session_login_status(telephone, 0)
            
            # 打印会话状态摘要
            self._print_session_status_summary(results, active_sessions)
            
            logger.info(f"成功启动 {len(active_sessions)} 个会话")
            return active_sessions
            
        except Exception as e:
            logger.error(f"启动会话失败: {e}")
            return []
    
    def _print_session_status_summary(self, all_sessions: List[Dict], active_sessions: List[str]):
        """打印会话状态摘要"""
       
        print(f"总会话数: {len(all_sessions)}")
        print(f"成功启动: {len(active_sessions)}")
        print(f"启动失败: {len(all_sessions) - len(active_sessions)}")
        
        if active_sessions:
            print(f"\n✅ 成功启动的会话 (账户状态正常):")
            for session in active_sessions:
                print(f"  📱 {session}")
        
        failed_sessions = []
        for row in all_sessions:
            telephone = row.get('telephone', '').strip()
            if telephone and telephone not in active_sessions:
                failed_sessions.append(telephone)
        
        if failed_sessions:
            print(f"\n❌ 启动失败的会话:")
            for session in failed_sessions:
                session_file = self.sessions_dir / f"{session}.session"
                if session_file.exists():
                    # 尝试从数据库获取状态信息
                    try:
                        if self.database_manager:
                            results = self.database_manager.execute_query(
                                "SELECT status, last_error FROM telegram_sessions WHERE telephone = %s", 
                                (session,)
                            )
                            if results:
                                status = results[0]['status']
                                error = results[0]['last_error'] or "未知错误"
                                status_names = {
                                    0: "被限制/禁用",
                                    1: "正常",
                                    2: "频率限制",
                                    3: "被删除",
                                    4: "被冻结",
                                    5: "未知错误"
                                }
                                status_name = status_names.get(status, f"状态{status}")
                                print(f"  ⚠️  {session} (status={status}, {status_name}) - {error}")
                            else:
                                print(f"  ⚠️  {session} (session文件存在但启动失败)")
                        else:
                            print(f"  ⚠️  {session} (session文件存在但启动失败)")
                    except Exception:
                        print(f"  ⚠️  {session} (session文件存在但启动失败)")
                else:
                    print(f"  📄 {session} (session文件不存在)")
        
        print("-" * 60)
    
    def _get_status_code(self, account_status: str) -> int:
        """根据账户状态获取对应的status代码"""
        status_mapping = {
            "normal": 1,        # 正常
            "restricted": 0,    # 被限制
            "deleted": 3,       # 被删除
            "frozen": 4,        # 被冻结
            "flood_wait": 2,    # 频率限制
            "unknown_error": 5, # 未知错误
            "invalid": 3,       # 无效账户
            "check_failed": 5,  # 检查失败
            "no_user_info": 5   # 无用户信息
        }
        return status_mapping.get(account_status, 5)  # 默认为未知错误
    
    async def _check_account_status(self, client: TelegramClient, session_name: str) -> str:
        """检查账户状态 - 只校验是否可以发送消息"""
        try:
            # 获取当前用户信息
            me = await client.get_me()
            
            if not me:
                return "no_user_info"
            
            # 检查账户是否被限制
            if hasattr(me, 'restricted') and me.restricted:
                return "restricted"
            
            # 检查账户是否被删除
            if hasattr(me, 'deleted') and me.deleted:
                return "deleted"
            
            # 尝试发送消息给自己来检测账户状态
            try:
                # 尝试发送一个测试消息给自己（不实际发送）
               
                # 这里不实际发送消息，只是测试权限

                # 尝试获取自己的对话列表来验证消息发送权限
                dialogs = await client.get_dialogs(limit=1)
                if not dialogs:
                    logger.warning("无法获取对话列表，可能是账户被限制")
                    return "restricted"
                
                logger.info("消息发送权限检测通过")
                return "normal"
                
            except ImportError:
                return "unknown_error"
            except Exception as e:
                
                if "AUTH_KEY_UNREGISTERED" in str(e):
                    return "frozen"
                elif "USER_RESTRICTED" in str(e):
                    return "restricted"
                elif "FLOOD_WAIT" in str(e):
                    return "flood_wait"
                else:
                    # 其他权限错误也标记为未知错误
                    return "unknown_error"
            
        except Exception as e:
            logger.error(f"检查账户状态失败: {e}")
            return "check_failed"
    
    def _update_session_login_status(self, telephone: str, is_login: int):
        """更新数据库中的is_login状态"""
        try:
            from database_manager import database_manager
            if not database_manager:
                return
            
            sql = "UPDATE telegram_sessions SET is_login = %s WHERE telephone = %s"
            affected = database_manager.execute_update(sql, (is_login, telephone))
            if affected > 0:
                logger.info(f"更新会话 {telephone} 的is_login状态为 {is_login}")
            else:
                logger.warning(f"未找到会话 {telephone} 的记录")
        except Exception as e:
            logger.error(f"更新会话登录状态失败 {telephone}: {e}")
    
    def _update_telegram_session_status_only(self, telephone: str, status: int):
        """更新数据库中的status状态（仅状态）"""
        try:
            from database_manager import database_manager
            if not database_manager:
                return
            
            sql = "UPDATE telegram_sessions SET status = %s WHERE telephone = %s"
            affected = database_manager.execute_update(sql, (status, telephone))
            if affected > 0:
                logger.info(f"更新会话 {telephone} 的status状态为 {status}")
            else:
                logger.warning(f"未找到会话 {telephone} 的记录")
        except Exception as e:
            logger.error(f"更新会话状态失败 {telephone}: {e}")
    
    def _update_telegram_session_status(self, session_id: str, status: int, error_message: str = ""):
        """更新telegram_sessions表中的状态和错误信息"""
        try:
            from database_manager import database_manager
            if not database_manager:
                return
            
            # 使用session_id作为telephone进行更新
            sql = """
                UPDATE telegram_sessions 
                SET status = %s, last_error = %s, error_count = error_count + 1
                WHERE telephone = %s
            """
            affected = database_manager.execute_update(sql, (status, error_message, session_id))
            if affected > 0:
                logger.info(f"更新会话 {session_id} 的telegram_sessions状态为 {status}: {error_message}")
            else:
                logger.warning(f"未找到会话 {session_id} 的telegram_sessions记录")
        except Exception as e:
            logger.error(f"更新telegram_sessions状态失败 {session_id}: {e}")

    def get_session_info(self, session_id: str) -> Dict:
        """获取会话详细信息"""
        if not self.database_manager:
            logger.warning("数据库管理器未初始化，返回空字典")
            return {}
            
        try:
            sql = '''
                SELECT telephone, username, last_used, error_count, last_error, first_name, last_name
                FROM telegram_sessions WHERE telephone = %s AND status = 1
            '''
            results = self.database_manager.execute_query(sql, (session_id,))
            
            if results:
                row = results[0]
                status = self.get_session_status(session_id)
                return {
                    'session_id': row['telephone'],
                    'phone_number': row['telephone'],
                    'username': row['username'],
                    'first_name': row['first_name'],
                    'last_name': row['last_name'],
                    'last_used': row['last_used'],
                    'error_count': row['error_count'],
                    'last_error': row['last_error'],
                    'is_connected': status.is_connected if status else False,
                    'is_authorized': status.is_authorized if status else False,
                    'last_activity': status.last_activity.isoformat() if status else None
                }
            else:
                return {}
        except Exception as e:
            logger.error(f"获取会话信息失败: {e}")
            return {}

# 全局会话管理器实例
session_manager = None

def init_session_manager(database_manager=None):
    """初始化全局会话管理器"""
    global session_manager
    session_manager = SessionManager(database_manager=database_manager)
    return session_manager

def get_session_manager():
    """获取全局会话管理器实例"""
    global session_manager
    if session_manager is None:
        session_manager = SessionManager()
    return session_manager
