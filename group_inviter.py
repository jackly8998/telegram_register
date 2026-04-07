"""
群组邀请管理器 - 负责群组拉人功能的业务逻辑
"""

import asyncio
import logging
import random
import time
from datetime import datetime, timedelta
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Set, Callable, Any
from dataclasses import dataclass
from telethon import TelegramClient
from telethon.errors import (
    PeerFloodError, FloodWaitError, PhoneNumberBannedError,
    UserNotMutualContactError, UserBannedInChannelError, 
    UserChannelsTooMuchError, UserPrivacyRestrictedError, 
    UserBlockedError, UserDeactivatedError, UserAlreadyParticipantError,
    ChatAdminRequiredError, UserNotParticipantError, UserDeletedError
)
from telethon.tl.functions.channels import (
    JoinChannelRequest,
    InviteToChannelRequest,
    EditAdminRequest,
    GetFullChannelRequest,
    GetParticipantRequest,
    LeaveChannelRequest
)
from telethon.tl.functions.messages import (
    ImportChatInviteRequest,
    CheckChatInviteRequest,
    EditChatAdminRequest,
    AddChatUserRequest,
    GetFullChatRequest
)
from telethon.tl.types import ChatAdminRights, ChannelParticipantAdmin, ChannelParticipantCreator
from env_config import env_config
from invite_config_loader import get_invite_config_loader
from telethon.tl.types import InputPeerChannel, User, InputChannel, InputPeerChat, InputPeerUser, InputUser, InputPhoneContact
from telethon.tl.functions.contacts import ImportContactsRequest
from structured_logging import log_event

# 全局锁，用于序列化 admin 会话的使用，避免 "database is locked"
_admin_client_lock = asyncio.Lock()

@dataclass
class InviteConfig:
    """邀请配置"""
    target_group: str                    # 目标群组
    total_invite_count: int              # 总邀请人数
    invite_per_session: int              # 每个session邀请人数
    batch_size: int = 5                  # 每批邀请人数
    min_delay: float = 30.0              # 最小延迟(秒)
    max_delay: float = 60.0              # 最大延迟(秒)
    retry_attempts: int = 3              # 重试次数
    flood_wait_multiplier: float = 1.2   # 洪水等待时间倍数
    invite_deply: float = 10.0           # 进群后间隔时间(秒)

@dataclass
class InviteResult:
    """邀请结果"""
    session_name: str
    success_count: int = 0
    failed_count: int = 0
    blocked_count: int = 0
    privacy_restricted_count: int = 0
    banned_count: int = 0
    flood_wait_count: int = 0
    errors: List[str] = None
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = []

class UserManager:
    """用户管理器 - 从数据库管理待邀请用户列表"""
    
    def __init__(self, usernames_file: str = 'usernames.txt', invited_file: str = 'invited.txt'):
        # 保持参数兼容性，但实际使用数据库
        self.usernames_file = Path(usernames_file)
        self.invited_file = Path(invited_file)
        self.logger = logging.getLogger(f"{__name__}.UserManager")
        
        # 导入数据库管理器
        try:
            from database_manager import database_manager
            self.db = database_manager
        except ImportError:
            self.logger.error("无法导入数据库管理器")
            self.db = None
        
        self._all_usernames: Set[str] = set()
        self._available_usernames: List[str] = []
    
    def load_usernames(self, limit: Optional[int] = None) -> bool:
        """从数据库加载用户名列表"""
        try:
            if not self.db:
                self.logger.error("数据库连接不可用")
                return False
            
            # 从数据库查询状态为0（待邀请）的用户
            sql = """
                SELECT username FROM t_invite_users 
                WHERE (status = 0 OR status IS NULL) AND username IS NOT NULL AND username != ''
                ORDER BY RAND()
            """
            if limit:
                sql += f" LIMIT {limit}"
            
            results = self.db.execute_query(sql)
            
            if not results:
                self.logger.warning("数据库中没有找到待邀请的用户")
                return False
            
            # 提取用户名并验证格式
            raw_usernames = []
            for row in results:
                username = row.get('username', '').strip()
                if not username:
                    continue
                
                # 提取可能的用户名
                if 't.me/' in username:
                    try:
                        seg = username.split('t.me/', 1)[1]
                        seg = seg.split('?', 1)[0]
                        seg = seg.strip('/').lstrip('+')
                        username = seg
                    except Exception:
                        pass
                
                username = username.lstrip('@').strip()
                
                # 校验格式：5-32位 字母/数字/下划线，且不是纯数字
                import re
                if re.fullmatch(r"[A-Za-z0-9_]{5,32}", username) and not username.isdigit():
                    raw_usernames.append(username)
                else:
                    self.logger.debug(f"丢弃无效用户名: {username}")
            
            self._all_usernames = set(raw_usernames)
            self._available_usernames = list(raw_usernames)
            random.shuffle(self._available_usernames)  # 随机打乱
            
            if limit:
                self.logger.info(f"从数据库加载有效用户名 {len(self._available_usernames)} 个 (限制: {limit})")
            else:
                self.logger.info(f"从数据库加载有效用户名 {len(self._available_usernames)} 个")
            return len(self._available_usernames) > 0
            
        except Exception as e:
            self.logger.error(f"从数据库加载用户名失败: {e}")
            return False
    
    def get_batch(self, batch_size: int) -> List[str]:
        """获取一批用户名"""
        if not self._available_usernames:
            return []
        
        batch = self._available_usernames[:batch_size]
        self._available_usernames = self._available_usernames[batch_size:]
        return batch
    
    def mark_invited(self, usernames: List[str]):
        """标记用户为已邀请（更新数据库）"""
        try:
            if not self.db:
                self.logger.error("数据库连接不可用，无法标记已邀请用户")
                return
            
            # 批量更新数据库中的邀请状态
            for username in usernames:
                sql = """
                    UPDATE t_invite_users 
                    SET status = 1, is_invited = 1 
                    WHERE username = %s
                """
                affected = self.db.execute_update(sql, (username,))
                if affected == 0:
                    self.logger.warning(f"未找到用户名 {username} 的记录")
            
            self.logger.info(f"成功标记 {len(usernames)} 个用户为已邀请")
            
        except Exception as e:
            self.logger.error(f"标记已邀请用户失败: {e}")
    
    def remove_usernames(self, usernames: List[str]):
        """从数据库中删除无法解析的用户名"""
        try:
            if not self.db:
                self.logger.error("数据库连接不可用，无法删除无效用户名")
                return
            
            # 从内存中移除
            for username in usernames:
                if username in self._all_usernames:
                    self._all_usernames.discard(username)
                if username in self._available_usernames:
                    self._available_usernames.remove(username)
            
            # 从数据库中标记无效用户名为状态3（用户不存在）
            for username in usernames:
                sql = "UPDATE t_invite_users SET status = 3 WHERE username = %s"
                affected = self.db.execute_update(sql, (username,))
                if affected > 0:
                    self.logger.info(f"用户 {username} 已标记为状态3（用户不存在）")
                else:
                    self.logger.warning(f"未找到用户名 {username} 的记录")
            
            self.logger.info(f"成功删除 {len(usernames)} 个无效用户名")
            
        except Exception as e:
            self.logger.error(f"删除无效用户名失败: {e}")

class GroupInviter:
    """群组邀请器 - 负责具体的邀请逻辑"""
    
    def __init__(self, client: TelegramClient, session_name: str):
        self.client = client
        self.session_name = session_name
        self.logger = logging.getLogger(f"{__name__}.GroupInviter.{session_name}")
        self.target_group_entity = None
        self.is_admin = False
        # 隐私受限用户缓存文件
        self.privacy_blocked_file = Path('privacy_blocked.txt')
        self._privacy_blocked_cache: Set[str] = set()
        self._load_privacy_blocked()

    def _load_privacy_blocked(self):
        try:
            if self.privacy_blocked_file.exists():
                with open(self.privacy_blocked_file, 'r', encoding='utf-8') as f:
                    self._privacy_blocked_cache = set(line.strip() for line in f if line.strip())
        except Exception:
            self._privacy_blocked_cache = set()

    def _mark_user_status(self, username: str, status: int, reason: str):
        """标记用户状态到数据库"""
        try:
            username = (username or '').strip().lstrip('@')
            if not username:
                self.logger.warning("用户名为空，跳过状态更新")
                return
            
            # 导入数据库管理器
            try:
                from database_manager import database_manager
                if database_manager:
                    # 更新用户状态
                    sql = """
                        UPDATE t_invite_users 
                        SET status = %s 
                        WHERE username = %s
                    """
                    self.logger.info(f"准备更新用户 {username} 状态为 {status}: {reason}")
                    affected = database_manager.execute_update(sql, (status, username))
                    if affected > 0:
                        self.logger.info(f"用户 {username} 状态已更新为 {status}: {reason}")
                    else:
                        self.logger.warning(f"未找到用户 {username} 的记录")
                else:
                    self.logger.error("数据库管理器不可用")
                    # 如果数据库不可用，回退到文件方式
                    self._mark_privacy_blocked_fallback(username)
            except ImportError as ie:
                self.logger.error(f"无法导入数据库管理器: {ie}")
                # 如果无法导入数据库管理器，回退到文件方式
                self._mark_privacy_blocked_fallback(username)
                
        except Exception as e:
            self.logger.error(f"标记用户状态失败 {username}: {e}")
            import traceback
            self.logger.error(f"详细错误信息: {traceback.format_exc()}")
    
    def _mark_user_invited(self, username: str):
        """标记用户为已邀请"""
        try:
            username = (username or '').strip().lstrip('@')
            if not username:
                self.logger.warning("用户名为空，跳过已邀请标记")
                return
            
            # 导入数据库管理器
            try:
                from database_manager import database_manager
                if database_manager:
                    # 更新用户为已邀请
                    sql = """
                        UPDATE t_invite_users 
                        SET is_invited = 1 
                        WHERE username = %s
                    """
                    self.logger.info(f"准备标记用户 {username} 为已邀请")
                    affected = database_manager.execute_update(sql, (username,))
                    if affected > 0:
                        self.logger.info(f"用户 {username} 已标记为已邀请")
                    else:
                        self.logger.warning(f"未找到用户 {username} 的记录")
                else:
                    self.logger.error("数据库管理器不可用")
            except ImportError as ie:
                self.logger.error(f"无法导入数据库管理器: {ie}")
                
        except Exception as e:
            self.logger.error(f"标记用户已邀请失败 {username}: {e}")
            import traceback
            self.logger.error(f"详细错误信息: {traceback.format_exc()}")
    
    def _update_session_in_group_status(self, session_name: str, in_group: int = 1):
        """更新session的入群状态"""
        try:
            session_name = (session_name or '').strip()
            if not session_name:
                self.logger.warning("session名称为空，跳过入群状态更新")
                return
            
            # 导入数据库管理器
            try:
                from database_manager import database_manager
                if database_manager:
                    # 更新session的入群状态
                    sql = """
                        UPDATE telegram_sessions 
                        SET in_group = %s 
                        WHERE telephone = %s
                    """
                    self.logger.info(f"准备更新session {session_name} 的入群状态为: {in_group}")
                    affected = database_manager.execute_update(sql, (in_group, session_name))
                    if affected > 0:
                        self.logger.info(f"Session {session_name} 入群状态已更新为: {in_group}")
                    else:
                        self.logger.warning(f"未找到session {session_name} 的记录")
                else:
                    self.logger.error("数据库管理器不可用")
            except ImportError as ie:
                self.logger.error(f"无法导入数据库管理器: {ie}")
                
        except Exception as e:
            self.logger.error(f"更新session入群状态失败 {session_name}: {e}")
            import traceback
            self.logger.error(f"详细错误信息: {traceback.format_exc()}")
    
    def _mark_privacy_blocked_fallback(self, username: str):
        """回退到文件方式的隐私受限标记"""
        try:
            if username not in self._privacy_blocked_cache:
                with open(self.privacy_blocked_file, 'a', encoding='utf-8') as f:
                    f.write(f"{username}\n")
                self._privacy_blocked_cache.add(username)
        except Exception:
            pass
    
    async def prepare_group(self, group_url: str) -> bool:
        """准备目标群组 - 检查成员身份，加入群组，设置管理员"""
        try:
            self.logger.info(f"开始准备群组: {group_url}")
            # 记录当前目标群组URL，供后续插入 t_invite_record 使用
            try:
                self.group_url = (group_url or '').strip()
            except Exception:
                self.group_url = str(group_url)

            # 检查当前session是否已经是管理员
            if not self.is_admin:
                admin_set = await self._ensure_admin_rights(group_url)
                if admin_set:
                    self.logger.info("管理员权限设置成功")
                else:
                    self.logger.error("当前session不是管理员，停止邀请流程")
                    return False

            # 解析目标群组实体
            self.target_group_entity = await self.client.get_input_entity(group_url)
            self.logger.info("目标群组解析成功")

        except Exception as e:
            self.logger.error(f"准备群组失败: {e}")
            return False

        return True
    
    async def _resolve_group_entity(self, group_url: str):
        """解析群组实体"""
        try:
            # 尝试直接解析
            entity = await self.client.get_entity(group_url)
            return entity
        except Exception as e:
            self.logger.warning(f"直接解析群组失败: {e}")
            
            # 尝试使用admin session解析
            try:
                async with _admin_client_lock:
                    # 改为按目标群从 t_invite_group.admin_id 关联 telegram_sessions 取管理员手机号作为 session 名称
                    admin_session_name = None
                    try:
                        from database_manager import database_manager
                        if database_manager and group_url:
                            rows = database_manager.execute_query(
                                (
                                    "SELECT s.telephone FROM telegram_sessions s "
                                    "JOIN t_invite_group g ON g.admin_id = s.id "
                                    "WHERE g.url = %s LIMIT 1"
                                ),
                                (str(group_url).strip(),)
                            )
                            if rows:
                                admin_session_name = (rows[0].get('telephone') or '').strip()
                    except Exception:
                        pass

                    # 回退：若数据库未配置，则沿用原有配置加载逻辑
                    if not admin_session_name:
                        admin_session_name = get_invite_config_loader().get_admin_session_name()
                    self.logger.info(f"Admin session名称: {admin_session_name}")
                    admin_session_path = Path(env_config.session_directory) / f"{admin_session_name}.session"
                    
                    if not admin_session_path.exists():
                        self.logger.error(f"Admin session不存在: {admin_session_path}")
                        return None
                    
                    admin_client = TelegramClient(str(admin_session_path), env_config.api_id, env_config.api_hash)
                    await admin_client.start()
                    
                    try:
                        entity = await admin_client.get_entity(group_url)
                        return entity
                    finally:
                        await admin_client.disconnect()
                        
            except Exception as admin_e:
                self.logger.error(f"Admin session解析群组失败: {admin_e}")
                return None
    
    async def _check_membership(self, group_entity) -> bool:
        """检查当前session是否在群组中"""
        try:
            await self.client(GetParticipantRequest(group_entity, 'me'))
            return True
        except UserNotParticipantError:
            return False
        except Exception as e:
            self.logger.warning(f"检查成员身份失败: {e}")
            return False
    
    async def _join_group(self, group_url: str, group_entity) -> bool:
        """加入群组"""
        try:
            url_lower = group_url.lower()
            
            # 处理邀请链接
            if 't.me/joinchat/' in url_lower or 't.me/+' in url_lower:
                invite_hash = group_url.split('/')[-1].lstrip('+')
                await self.client(ImportChatInviteRequest(invite_hash))
                return True
            
            # 处理公开群组
            elif 't.me/' in url_lower:
                username = group_url.split('/')[-1].split('?')[0].strip()
                await self.client(JoinChannelRequest(username))
                return True
            
            # 处理其他格式
            else:
                await self.client(JoinChannelRequest(group_entity))
                return True
                
        except UserAlreadyParticipantError:
            return True
        except Exception as e:
            self.logger.error(f"加入群组失败: {e}")
            return False
    
    async def _ensure_admin_rights(self, group_entity) -> bool:
        """确保当前session有管理员权限：若不是管理员，则由 admin_session 提升为管理员"""
        try:
            # 首先检查是否已经是管理员
            participant = await self.client(GetParticipantRequest(group_entity, 'me'))
            if isinstance(participant.participant, (ChannelParticipantAdmin, ChannelParticipantCreator)):
                self.logger.info("当前session已经是管理员")
                return True
            
            # 使用admin session设置当前session为管理员
            # 优先从数据库按群获取管理员手机号
            admin_session_name = None
            try:
                from database_manager import database_manager
                if database_manager and getattr(self, 'group_url', None):
                    rows = database_manager.execute_query(
                        (
                            "SELECT s.telephone FROM telegram_sessions s "
                            "JOIN t_invite_group g ON g.admin_id = s.id "
                            "WHERE g.url = %s LIMIT 1"
                        ),
                        (str(self.group_url).strip(),)
                    )
                    if rows:
                        admin_session_name = (rows[0].get('telephone') or '').strip()
            except Exception:
                admin_session_name = None

            # 回退到配置
            if not admin_session_name:
                cfg_loader = get_invite_config_loader()
                admin_session_name = cfg_loader.get_admin_session_name()

            # 管理员称号（rank）从配置读取
            cfg_loader = get_invite_config_loader()
            admin_rank = getattr(getattr(cfg_loader, 'settings', None), 'admin_rank', '管理员') or '管理员'
            admin_session_path = Path(env_config.session_directory) / f"{admin_session_name}.session"
            
            if not admin_session_path.exists():
                self.logger.error(f"Admin session不存在: {admin_session_path}")
                return False
            
            async with _admin_client_lock:
                admin_client = TelegramClient(str(admin_session_path), env_config.api_id, env_config.api_hash)
                await admin_client.start()
                
                try:
                    # 获取当前session的用户信息
                    me = await self.client.get_me()

                    # 解析群实体（用 admin_client，确保得到可用于管理操作的实体）
                    try:
                        admin_group_entity = await admin_client.get_entity(group_entity)
                    except Exception as re_ent_e:
                        self.logger.error(f"admin_session 解析群实体失败: {re_ent_e}")
                        return False

                    # 由 admin_client 解析当前 session 用户（优先用用户名，失败则用手机号导入通讯录解析）
                    inviter_user_for_admin = None
                    try:
                        if getattr(me, 'username', None):
                            inviter_user_for_admin = await admin_client.get_entity(f"@{me.username}")
                    except Exception:
                        inviter_user_for_admin = None

                    if inviter_user_for_admin is None:
                        phone = getattr(me, 'phone', None)
                        if phone:
                            try:
                                contacts = [InputPhoneContact(client_id=0, phone=phone, first_name="Inviter", last_name="")]
                                res = await admin_client(ImportContactsRequest(contacts))
                                # res.users 里包含解析到的用户
                                if res.users:
                                    inviter_user_for_admin = res.users[0]
                                else:
                                    # 也可尝试再次通过 phone 获取实体
                                    inviter_user_for_admin = await admin_client.get_entity(phone)
                            except Exception as import_e:
                                self.logger.error(f"admin_session 通过手机号解析当前session用户失败: {import_e}")
                                return False
                        else:
                            self.logger.error("当前session账号没有用户名且没有手机号，无法解析用户设置管理员")
                            return False

                    # 设置管理员权限 - 使用更兼容的权限配置
                    admin_rights = ChatAdminRights(
                        add_admins=False,  # 避免权限冲突
                        ban_users=True,
                        change_info=True,
                        delete_messages=True,
                        edit_messages=True,
                        invite_users=True,
                        pin_messages=True,
                        post_messages=False,  # 频道专用，群组不需要
                        manage_call=False  # 避免权限冲突
                    )

                    # 分类型调用正确的请求
                    from telethon.tl.types import Channel, Chat
                    self.logger.info(f"群组类型: {type(admin_group_entity).__name__}, 设置管理员: {inviter_user_for_admin.username or inviter_user_for_admin.phone}")
                    
                    if isinstance(admin_group_entity, Channel):
                        input_channel = InputChannel(admin_group_entity.id, admin_group_entity.access_hash)
                        # 先确保该 session 用户已在群中
                        try:
                            # 使用 InputUser 作为 user_id
                            inviter_input_user = InputUser(inviter_user_for_admin.id, inviter_user_for_admin.access_hash)
                            
                            await admin_client(InviteToChannelRequest(input_channel, [inviter_input_user]))
                            
                            self.logger.info("用户已加入频道")
                            # 更新session的入群状态
                            self._update_session_in_group_status(self.session_name, 1)
                        except UserAlreadyParticipantError:
                            self.logger.info("用户已在频道中")
                            # 更新session的入群状态
                            self._update_session_in_group_status(self.session_name, 1)
                        except Exception as invite_e:
                            self.logger.warning(f"邀请用户到频道失败: {invite_e}")
                        
                        # 设置管理员权限
                        try:
                            await admin_client(EditAdminRequest(
                                channel=input_channel,
                                user_id=InputUser(inviter_user_for_admin.id, inviter_user_for_admin.access_hash),
                                admin_rights=admin_rights,
                                rank=admin_rank
                            ))
                            self.logger.info(f"成功设置频道管理员: {admin_rank}")
                        except Exception as admin_e:
                            self.logger.error(f"设置频道管理员失败: {admin_e}")
                            # 尝试使用最小权限
                            try:
                                minimal_rights = ChatAdminRights(
                                    add_admins=False,
                                    ban_users=False,
                                    change_info=False,
                                    delete_messages=False,
                                    edit_messages=False,
                                    invite_users=True,  # 只保留邀请权限
                                    pin_messages=False,
                                    post_messages=False,
                                    manage_call=False
                                )
                                await admin_client(EditAdminRequest(
                                    channel=input_channel,
                                    user_id=InputUser(inviter_user_for_admin.id, inviter_user_for_admin.access_hash),
                                    admin_rights=minimal_rights,
                                    rank=admin_rank
                                ))
                                self.logger.info(f"使用最小权限成功设置频道管理员: {admin_rank}")
                            except Exception as minimal_e:
                                self.logger.error(f"最小权限设置也失败: {minimal_e}")
                                return False
                                
                    elif isinstance(admin_group_entity, Chat):
                        # 先确保该 session 用户已在群中
                        try:
                            await admin_client(AddChatUserRequest(
                                chat_id=admin_group_entity.id,
                                user_id=InputUser(inviter_user_for_admin.id, inviter_user_for_admin.access_hash),
                                fwd_limit=10
                            ))
                            self.logger.info("用户已加入群组")
                            # 更新session的入群状态
                            self._update_session_in_group_status(self.session_name, 1)
                        except UserAlreadyParticipantError:
                            self.logger.info("用户已在群组中")
                            # 更新session的入群状态
                            self._update_session_in_group_status(self.session_name, 1)
                        except Exception as add_e:
                            self.logger.warning(f"添加用户到群组失败: {add_e}")
                        
                        # 设置群组管理员
                        try:
                            await admin_client(EditChatAdminRequest(
                                chat_id=admin_group_entity.id,
                                user_id=InputUser(inviter_user_for_admin.id, inviter_user_for_admin.access_hash),
                                is_admin=True
                            ))
                            self.logger.info("成功设置群组管理员")
                        except Exception as chat_admin_e:
                            self.logger.error(f"设置群组管理员失败: {chat_admin_e}")
                            return False
                    else:
                        self.logger.error("无法识别的群组类型，无法设置管理员")
                        return False

                    self.logger.info("管理员权限设置成功")
                    return True
                    
                except Exception as e:
                    self.logger.error(f"设置管理员权限失败: {e}")
                    return False
                finally:
                    await admin_client.disconnect()
                    
        except Exception as e:
            #telegram_sessions status标记为6
            from database_manager import database_manager
            if database_manager:
                database_manager.execute_update(
                    "UPDATE telegram_sessions SET status = 6 WHERE telephone = %s", (self.session_name,)
                )

            self.logger.error(f"确保管理员权限失败: {e}")
            return False
    
    async def invite_users_batch(self, usernames: List[str]) -> Dict[str, Any]:
        """邀请一批用户"""
        result = {
            'success': [],
            'failed': [],
            'errors': [],
            'unresolved': []
        }
        
        if not self.target_group_entity:
            result['errors'].append("目标群组未设置")
            return result
        
        if not usernames:
            result['errors'].append("没有用户可邀请")
            return result
        
        # 解析用户实体（更健壮，支持 @name / name / 链接），并过滤隐私受限缓存用户
        users_to_invite = []
        for raw in usernames:
            u = (raw or '').strip()
            if not u:
                continue
            candidates = []
            base = u
            if 't.me/' in u:
                try:
                    seg = u.split('t.me/', 1)[1].split('?', 1)[0].strip('/').lstrip('+')
                    base = seg
                except Exception:
                    pass
            if base.startswith('@'):
                base = base.lstrip('@')
            # 尝试顺序：@name -> name -> 链接本体
            candidates.append(f"@{base}")
            candidates.append(base)
            if 't.me/' in u:
                candidates.append(u)
            resolved = None
            # 若在隐私受限缓存中，则直接跳过
            if base.lstrip('@') in self._privacy_blocked_cache:
                self.logger.info(f"跳过隐私受限用户(缓存): {base}")
                result['failed'].append(base)
                continue

            for cand in candidates:
                try:
                    ent = await self.client.get_entity(cand)
                    if isinstance(ent, User):
                        # 过滤删除/机器人账号
                        if getattr(ent, 'deleted', False):
                            self.logger.info(f"跳过已删除账号: {base}")
                            ent = None
                        elif getattr(ent, 'bot', False):
                            self.logger.info(f"跳过机器人账号: {base}")
                            ent = None
                        else:
                            resolved = ent
                            break
                except Exception:
                    continue
            if resolved is not None:
                users_to_invite.append(resolved)
            else:
                result['unresolved'].append(u)
        
        if not users_to_invite:
            result['errors'].append("没有有效的用户可邀请")
            return result
        
        # 执行邀请
        try:
            if isinstance(self.target_group_entity, InputPeerChannel):  # 超级群/频道：逐个邀请，便于细粒度错误处理
                for user in users_to_invite:
                    try:
                        input_user = InputUser(user.id, user.access_hash)
                        await self.client(InviteToChannelRequest(self.target_group_entity, [input_user]))
                        self.logger.info(f"已向超级群发送邀请请求: {user.username or user.id}")
                    except FloodWaitError as e:
                        self.logger.warning(f"FloodWait {e.seconds}s，用户 {user.username or user.id}")
                        log_event(
                            self.logger,
                            "invite_failed",
                            level=logging.WARNING,
                            session_name=self.session_name,
                            target_group=getattr(self, "group_url", None),
                            username=user.username or str(user.id),
                            error_type="FloodWait",
                            error_seconds=e.seconds,
                        )
                        result['errors'].append(f"FloodWait: {e.seconds}s")
                        result['failed'].append(user.username or str(user.id))
                        break
                    except PeerFloodError:
                        self.logger.error("触发PeerFlood，停止当前批次")
                        log_event(
                            self.logger,
                            "risk_peer_flood_hit",
                            level=logging.WARNING,
                            session_name=self.session_name,
                            target_group=getattr(self, "group_url", None),
                            username=user.username or str(user.id),
                            error_type="PeerFlood",
                        )
                        result['errors'].append("PeerFlood")
                        result['failed'].append(user.username or str(user.id))
                        break
                    except (UserPrivacyRestrictedError, UserChannelsTooMuchError, UserNotMutualContactError, UserBlockedError, UserBannedInChannelError, UserDeletedError) as ue:
                        self.logger.warning(f"用户限制，无法邀请 {user.username or user.id}: {ue.__class__.__name__}")
                        result['errors'].append(ue.__class__.__name__)
                        result['failed'].append(user.username or str(user.id))
                        # 根据错误类型设置不同的状态，并标记为已邀请
                        if isinstance(ue, UserPrivacyRestrictedError):
                            self._mark_user_status(user.username or str(user.id), 2, "隐私受限")
                        elif isinstance(ue, UserChannelsTooMuchError):
                            self._mark_user_status(user.username or str(user.id), 2, "频道数量限制")
                        elif isinstance(ue, UserNotMutualContactError):
                            self._mark_user_status(user.username or str(user.id), 2, "非互相关注")
                        elif isinstance(ue, UserBlockedError):
                            self._mark_user_status(user.username or str(user.id), 2, "用户被屏蔽")
                        elif isinstance(ue, UserBannedInChannelError):
                            self._mark_user_status(user.username or str(user.id), 2, "用户在频道中被封禁")
                        elif isinstance(ue, UserDeletedError):
                            self._mark_user_status(user.username or str(user.id), 3, "用户账户已删除")
                        # 标记为已邀请（无论成功失败）
                        self._mark_user_invited(user.username or str(user.id))
                    except ChatAdminRequiredError as ae:
                        self.logger.error(f"缺少管理员权限或权限不足: {ae}")
                        result['errors'].append("ChatAdminRequired")
                        result['failed'].append(user.username or str(user.id))
                        break
                    except Exception as ge:
                        msg = str(ge)
                        if 'CHAT_MEMBER_ADD_FAILED' in msg:
                            self.logger.warning(f"邀请失败（对方隐私/限制）: {user.username or user.id}")
                            result['errors'].append('CHAT_MEMBER_ADD_FAILED')
                            result['failed'].append(user.username or str(user.id))
                            self._mark_user_status(user.username or str(user.id), 2, "隐私/限制")
                        else:
                            self.logger.error(f"邀请用户发生未知错误 {user.username or user.id}: {msg}")
                            result['errors'].append(f"Unknown: {msg}")
                            result['failed'].append(user.username or str(user.id))
                            self._mark_user_status(user.username or str(user.id), 4, f"未知错误: {msg}")
                        # 标记为已邀请（无论成功失败）
                        self._mark_user_invited(user.username or str(user.id))
            else:  # 普通群：逐个添加
                for user in users_to_invite:
                    try:
                        await self.client(AddChatUserRequest(self.target_group_entity.chat_id, InputUser(user.id, user.access_hash), fwd_limit=10))
                        self.logger.info(f"已向普通群发送添加请求: {user.username or user.id}")
                    except FloodWaitError as e:
                        self.logger.warning(f"FloodWait {e.seconds}s，用户 {user.username or user.id}")
                        log_event(
                            self.logger,
                            "invite_failed",
                            level=logging.WARNING,
                            session_name=self.session_name,
                            target_group=getattr(self, "group_url", None),
                            username=user.username or str(user.id),
                            error_type="FloodWait",
                            error_seconds=e.seconds,
                        )
                        result['errors'].append(f"FloodWait: {e.seconds}s")
                        result['failed'].append(user.username or str(user.id))
                        break
                    except (UserPrivacyRestrictedError, UserChannelsTooMuchError, UserNotMutualContactError, UserBlockedError, UserDeletedError) as ue:
                        self.logger.warning(f"用户限制，无法添加 {user.username or user.id}: {ue.__class__.__name__}")
                        result['errors'].append(ue.__class__.__name__)
                        result['failed'].append(user.username or str(user.id))
                        # 根据错误类型设置不同的状态，并标记为已邀请
                        if isinstance(ue, UserPrivacyRestrictedError):
                            self._mark_user_status(user.username or str(user.id), 2, "隐私受限")
                        elif isinstance(ue, UserChannelsTooMuchError):
                            self._mark_user_status(user.username or str(user.id), 2, "频道数量限制")
                        elif isinstance(ue, UserNotMutualContactError):
                            self._mark_user_status(user.username or str(user.id), 2, "非互相关注")
                        elif isinstance(ue, UserBlockedError):
                            self._mark_user_status(user.username or str(user.id), 2, "用户被屏蔽")
                        elif isinstance(ue, UserDeletedError):
                            self._mark_user_status(user.username or str(user.id), 3, "用户账户已删除")
                        # 标记为已邀请（无论成功失败）
                        self._mark_user_invited(user.username or str(user.id))
                    except Exception as add_e:
                        self.logger.warning(f"添加用户到普通群失败: {user.username or user.id}, 错误: {add_e}")
                        result['errors'].append(f"Unknown: {add_e}")
                        result['failed'].append(user.username or str(user.id))
                        self._mark_user_status(user.username or str(user.id), 4, f"普通群添加失败: {add_e}")
                        # 标记为已邀请（无论成功失败）
                        self._mark_user_invited(user.username or str(user.id))

            # 轻量验证：仅在具备管理员权限时尝试验证；否则以 API 调用是否异常作为结果依据
            await asyncio.sleep(1)
            if self.is_admin:
                self.logger.info(f"开始验证邀请结果，is_admin={self.is_admin}")
                for user in users_to_invite:
                    username = user.username or str(user.id)
                    try:
                        participant = await self.client(GetParticipantRequest(self.target_group_entity, user))
                        if participant:
                            if username not in result['failed']:
                                result['success'].append(username)
                                self.logger.info(f"✅ 确认成功邀请用户: {username}")
                                # 标记成功邀请的用户
                                self._mark_user_invited(username)
                        else:
                            result['failed'].append(username)
                            self.logger.warning(f"❌ 邀请可能失败: {username}")
                    except Exception as ve:
                        # 管理员权限不足或其他限制
                        self.logger.warning(f"验证跳过: {username}, {ve}")
                        # 如果验证失败，但邀请请求没有异常，则认为是成功的
                        if username not in result['failed']:
                            result['success'].append(username)
                            self.logger.info(f"✅ 邀请请求成功（验证跳过）: {username}")
                            # 标记成功邀请的用户
                            self._mark_user_invited(username)
            else:
                # 如果没有管理员权限，假设所有没有异常的邀请都是成功的
                self.logger.info(f"无管理员权限验证，假设邀请成功，is_admin={self.is_admin}")
                for user in users_to_invite:
                    username = user.username or str(user.id)
                    if username not in result['failed']:
                        result['success'].append(username)
                        self.logger.info(f"✅ 假设成功邀请用户: {username}")
                        # 标记成功邀请的用户
                        self._mark_user_invited(username)
                
        except UserAlreadyParticipantError:
            # 部分用户已在群中
            for user in users_to_invite:
                username = user.username or str(user.id)
                result['success'].append(username)
                self.logger.info(f"用户已在群中: {username}")
                # 标记已在群中的用户为已邀请
                self._mark_user_invited(username)
                
        except FloodWaitError as e:
            self.logger.warning(f"触发洪水限制，需等待 {e.seconds} 秒")
            result['errors'].append(f"FloodWait: {e.seconds}秒")
            result['failed'].extend(usernames)
            
        except PeerFloodError:
            self.logger.error("触发Peer洪水限制")
            result['errors'].append("PeerFlood: 账号被限制")
            result['failed'].extend(usernames)
            
        except UserChannelsTooMuchError:
            self.logger.error("用户加入的频道过多")
            result['errors'].append("UserChannelsTooMuch: 用户频道数量限制")
            result['failed'].extend(usernames)
            
        except UserPrivacyRestrictedError:
            self.logger.error("用户隐私限制")
            result['errors'].append("UserPrivacyRestricted: 用户隐私设置限制")
            result['failed'].extend(usernames)
            # 批量标记用户状态
            for username in usernames:
                self._mark_user_status(username, 2, "隐私设置限制")
                self._mark_user_invited(username)
            
        except UserDeletedError:
            self.logger.error("用户账户已删除")
            result['errors'].append("UserDeleted: 用户账户已删除")
            result['failed'].extend(usernames)
            # 批量标记用户状态
            for username in usernames:
                self._mark_user_status(username, 3, "用户账户已删除")
                self._mark_user_invited(username)
            
        except UserBannedInChannelError:
            self.logger.error("用户在频道中被封禁")
            result['errors'].append("UserBannedInChannel: 用户在频道中被封禁")
            result['failed'].extend(usernames)
            # 批量标记用户状态
            for username in usernames:
                self._mark_user_status(username, 2, "在频道中被封禁")
                self._mark_user_invited(username)
            
        except UserNotMutualContactError:
            self.logger.error("用户不是互相关注")
            result['errors'].append("UserNotMutualContact: 用户不是互相关注")
            result['failed'].extend(usernames)
            # 批量标记用户状态
            for username in usernames:
                self._mark_user_status(username, 2, "非互相关注")
                self._mark_user_invited(username)
            
        except UserBlockedError:
            self.logger.error("用户被屏蔽")
            result['errors'].append("UserBlocked: 用户被屏蔽")
            result['failed'].extend(usernames)
            # 批量标记用户状态
            for username in usernames:
                self._mark_user_status(username, 2, "用户被屏蔽")
                self._mark_user_invited(username)
            
        except Exception as e:
            self.logger.error(f"邀请用户时发生错误: {str(e)}")
            result['errors'].append(f"Unknown error: {str(e)}")
            result['failed'].extend(usernames)
            # 批量标记用户状态
            for username in usernames:
                self._mark_user_status(username, 4, f"邀请错误: {str(e)}")
                self._mark_user_invited(username)
        
        return result

class InviteManager:
    """邀请管理器 - 协调整个邀请流程"""
    
    def __init__(self, session_manager, user_manager: UserManager):
        self.session_manager = session_manager
        self.user_manager = user_manager
        self.logger = logging.getLogger(f"{__name__}.InviteManager")
        self.config = get_invite_config_loader()

    @staticmethod
    def _classify_error_status(errors: List[str]) -> str:
        """将错误信息归类为记录状态。"""
        if not errors:
            return "failed"
        text = " | ".join(str(e or "") for e in errors).lower()
        if "peerflood" in text or "peer_flood" in text:
            return "peer_flood"
        if "floodwait" in text or "flood_wait" in text:
            return "flood_wait"
        if "privacy" in text:
            return "privacy_restricted"
        if "deactivated" in text or "deleted" in text:
            return "user_deactivated"
        return "failed"

    def _persist_invite_records(
        self,
        session_name: str,
        target_group: str,
        invite_result: Dict[str, Any],
        started_at: datetime
    ):
        """写入 t_invite_record 成功/失败记录。"""
        try:
            from database_manager import database_manager
            if not database_manager:
                self.logger.warning("数据库管理器不可用，跳过邀请记录写入")
                return

            sql = (
                "INSERT INTO t_invite_record "
                "(group_url, session_telephone, target_username, invite_time, status, error_message, owner_uid) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)"
            )

            success_users = list(dict.fromkeys(invite_result.get("success", []) or []))
            failed_users = list(
                dict.fromkeys(
                    (invite_result.get("failed", []) or []) +
                    (invite_result.get("unresolved", []) or [])
                )
            )
            errors = invite_result.get("errors", []) or []
            failed_status = self._classify_error_status(errors)
            failed_error_message = " | ".join(str(e) for e in errors) if errors else None

            for uname in success_users:
                target_username = (uname or "").strip().lstrip("@")
                if not target_username:
                    continue
                database_manager.execute_update(
                    sql,
                    (target_group, session_name, target_username, started_at, "success", None, 0)
                )

            for uname in failed_users:
                target_username = (uname or "").strip().lstrip("@")
                if not target_username:
                    continue
                database_manager.execute_update(
                    sql,
                    (target_group, session_name, target_username, started_at, failed_status, failed_error_message, 0)
                )
        except Exception as e:
            self.logger.warning(f"写入邀请记录时出现异常: {e}")
    
    async def invite_with_session(self, session_name: str, invite_config: InviteConfig) -> InviteResult:
        """使用指定session执行邀请"""
        result = InviteResult(session_name=session_name)
        
        try:
            # 获取session客户端
            client = await self.session_manager.get_client(session_name)
            if not client:
                result.errors.append(f"无法获取session客户端: {session_name}")
                return result
            
            # 创建邀请器
            inviter = GroupInviter(client, session_name)
            
            # 准备群组
            prepared = await inviter.prepare_group(invite_config.target_group)
            if not prepared:
                result.errors.append("群组准备失败")
                return result
            
            # 获取待邀请用户
            usernames = self.user_manager.get_batch(invite_config.invite_per_session)
            if not usernames:
                result.errors.append("没有可邀请的用户")
                return result
            
            self.logger.info(f"Session {session_name} 开始邀请 {len(usernames)} 个用户:{usernames}")
            log_event(
                self.logger,
                "invite_session_started",
                session_name=session_name,
                target_group=invite_config.target_group,
                batch_count=len(usernames),
            )
            
            # 执行邀请
            invite_started_at = datetime.now()
            perf_start = time.perf_counter()
            invite_result = await inviter.invite_users_batch(usernames)
            elapsed_ms = (time.perf_counter() - perf_start) * 1000.0
            
            # 统计结果
            result.success_count = len(invite_result.get('success', []))
            result.failed_count = len(invite_result.get('failed', []))
            result.blocked_count = len(invite_result.get('blocked', []))
            result.privacy_restricted_count = len(invite_result.get('privacy_restricted', []))
            result.banned_count = len(invite_result.get('banned', []))
            result.flood_wait_count = len(invite_result.get('flood_wait', []))
            result.errors.extend(invite_result.get('errors', []))
            if result.success_count > 0:
                log_event(
                    self.logger,
                    "invite_success",
                    session_name=session_name,
                    target_group=invite_config.target_group,
                    success_count=result.success_count,
                    failed_count=result.failed_count,
                )
            if result.errors:
                log_event(
                    self.logger,
                    "invite_failed",
                    level=logging.WARNING,
                    session_name=session_name,
                    target_group=invite_config.target_group,
                    failed_count=result.failed_count,
                    errors=result.errors,
                )
            self._persist_invite_records(
                session_name=session_name,
                target_group=invite_config.target_group,
                invite_result=invite_result,
                started_at=invite_started_at
            )
            
            self.logger.info(
                f"Session {session_name} 邀请完成: 成功 {result.success_count}, "
                f"失败 {result.failed_count}, 耗时 {elapsed_ms:.0f}ms"
            )
            
        except Exception as e:
            self.logger.error(f"Session {session_name} 邀请失败: {e}")
            result.errors.append(str(e))
        
        return result
    
    async def run_invite_campaign(self, campaign_name: str) -> List[InviteResult]:
        """运行邀请活动"""
        try:
            # 获取活动配置
            campaign = self.config.get_campaign(campaign_name)
            if not campaign:
                self.logger.error(f"找不到邀请活动: {campaign_name}")
                return []
            
            if not campaign.enabled:
                self.logger.warning(f"邀请活动已禁用: {campaign_name}")
                return []
            
            # 先获取可用session
            available_sessions = self.session_manager.get_active_sessions()
            if not available_sessions:
                self.logger.error("没有可用的session")
                return []
            
            # 根据可用session数量计算需要加载的用户名数量
            total_needed_users = len(available_sessions) * campaign.invite_per_session
            self.logger.info(f"需要加载用户名数量: {total_needed_users} (session数: {len(available_sessions)} × 每session邀请数: {campaign.invite_per_session})")
            
            # 加载用户名（根据实际需要数量）
            if not self.user_manager.load_usernames(limit=total_needed_users):
                self.logger.error("加载用户名失败")
                return []
            
            self.logger.info(f"开始邀请活动: {campaign_name}")
            self.logger.info(f"目标群组: {campaign.target_group}")
            self.logger.info(f"总邀请数量: {campaign.total_invite_count}")
            self.logger.info(f"可用session数量: {len(available_sessions)}")
            
            # 创建邀请配置
            invite_config = InviteConfig(
                target_group=campaign.target_group,
                total_invite_count=campaign.total_invite_count,
                invite_per_session=campaign.invite_per_session,
                batch_size=campaign.batch_size,
                min_delay=campaign.min_delay,
                max_delay=campaign.max_delay
            )
            
            # 执行邀请
            results = []
            total_invited = 0
            
            for session_name in available_sessions:
                if total_invited >= campaign.total_invite_count:
                    break
                
                result = await self.invite_with_session(session_name, invite_config)
                results.append(result)
                
                total_invited += result.success_count
                
                if result.errors:
                    self.logger.warning(f"Session {session_name} 出现错误: {result.errors}")
            
            self.logger.info(f"邀请活动完成: 总共邀请 {total_invited} 个用户")
            return results
            
        except Exception as e:
            self.logger.error(f"运行邀请活动失败: {e}")
            return [] 
