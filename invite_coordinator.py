"""
邀请业务协调器 - 整合群组邀请功能到现有的模块化框架中
"""

import asyncio
import logging
import random
import time
from collections import deque
from datetime import datetime
from typing import Dict, List, Optional, Any, Set, Tuple
from pathlib import Path

from session_manager import get_session_manager
from group_inviter import InviteManager, InviteConfig, InviteResult
from env_config import env_config
from telethon import TelegramClient
from structured_logging import log_event

class InviteRateLimiter:
    """邀请限速器（滑动窗口）：按账号、按IP、按全局限制"""

    def __init__(
        self,
        window_seconds: int = 3600,
        max_per_session: int = 20,
        max_per_ip: int = 50,
        max_global: int = 300,
    ):
        self.window_seconds = max(int(window_seconds or 3600), 1)
        self.max_per_session = max(int(max_per_session or 0), 0)
        self.max_per_ip = max(int(max_per_ip or 0), 0)
        self.max_global = max(int(max_global or 0), 0)
        self._global_events = deque()
        self._session_events: Dict[str, deque] = {}
        self._ip_events: Dict[str, deque] = {}

    def _trim(self, q: deque, now_ts: float):
        cutoff = now_ts - self.window_seconds
        while q and q[0] <= cutoff:
            q.popleft()

    def allow(self, session_name: str, ip_key: str) -> Tuple[bool, str]:
        now_ts = time.time()
        self._trim(self._global_events, now_ts)
        if self.max_global > 0 and len(self._global_events) >= self.max_global:
            return False, f"global limit reached {len(self._global_events)}/{self.max_global}"

        sq = self._session_events.setdefault(session_name, deque())
        self._trim(sq, now_ts)
        if self.max_per_session > 0 and len(sq) >= self.max_per_session:
            return False, f"session limit reached {len(sq)}/{self.max_per_session}"

        iq = self._ip_events.setdefault(ip_key, deque())
        self._trim(iq, now_ts)
        if self.max_per_ip > 0 and len(iq) >= self.max_per_ip:
            return False, f"ip limit reached {len(iq)}/{self.max_per_ip}"

        self._global_events.append(now_ts)
        sq.append(now_ts)
        iq.append(now_ts)
        return True, ""

class InviteCoordinator:
    """邀请业务协调器 - 协调Session管理器和邀请管理器"""
    
    def __init__(self, config: dict = None, session_manager=None):
        self.config = config or {}
        self.session_manager = session_manager or get_session_manager()
        
        # 初始化组件
        self.invite_manager: Optional[InviteManager] = None
        
        # 状态管理
        self.is_running = False
        self.current_campaign = None
        self.excluded_sessions: Set[str] = set()
        self.peer_flooded_file = Path('peer_floooder.txt')  # 记录触发PeerFlood的session
        
        # 日志
        self.logger = logging.getLogger(f"{__name__}.InviteCoordinator")
    


    def set_excluded_sessions(self, session_names: List[str]):
        """设置需要排除用于拉人的session（如管理员session）"""
        self.excluded_sessions = set(name.strip() for name in session_names if name and name.strip())
    
    def _is_invite_enabled(self) -> bool:
        """人工总开关：支持运行时热更新"""
        try:
            from dotenv import load_dotenv
            load_dotenv(override=True)
        except Exception as e:
            self.logger.debug(f"刷新环境变量失败，使用当前进程配置: {e}")
        return bool(getattr(env_config, "invite_enabled", True))
    
    async def _on_session_connected(self, session_name: str, user_info: str):
        """Session连接成功回调"""
        self.logger.info(f"邀请Session {session_name} 连接成功: {user_info}")
        print(f"✅ 邀请Session {session_name} 连接成功: {user_info}")
    
    async def _on_session_disconnected(self, session_name: str):
        """Session断开连接回调"""
        self.logger.warning(f"邀请Session {session_name} 连接断开")
        print(f"⚠️  邀请Session {session_name} 连接断开")
    
    async def _on_session_error(self, session_name: str, error_type: str, error_msg: str):
        """Session错误回调"""
        self.logger.error(f"邀请Session {session_name} 错误 [{error_type}]: {error_msg}")
        print(f"❌ 邀请Session {session_name} 错误 [{error_type}]: {error_msg}")
    
    def create_invite_manager(self, config: InviteConfig) -> InviteManager:
        """创建邀请管理器"""
        # 创建用户管理器
        from group_inviter import UserManager
        user_manager = UserManager()
        
        invite_manager = InviteManager(self.session_manager, user_manager)
        
        return invite_manager
    
    async def _on_invite_session_start(self, session_name: str):
        """邀请Session开始回调"""
        self.logger.info(f"Session {session_name} 开始邀请")
        print(f"🚀 Session {session_name} 开始邀请")
    
    async def _on_invite_session_complete(self, session_name: str, result: InviteResult):
        """邀请Session完成回调"""
        self.logger.info(f"Session {session_name} 邀请完成: 成功 {result.success_count}, 失败 {result.failed_count}")
        print(f"✅ Session {session_name} 邀请完成: 成功 {result.success_count}, 失败 {result.failed_count}")
    
    async def _on_invite_success(self, session_name: str, usernames: List[str]):
        """邀请成功回调"""
        self.logger.info(f"Session {session_name} 成功邀请 {len(usernames)} 个用户")
        print(f"🎯 Session {session_name} 成功邀请 {len(usernames)} 个用户")
    
    async def _on_invite_error(self, session_name: str, usernames: List[str], errors: List[str]):
        """邀请错误回调"""
        self.logger.warning(f"Session {session_name} 邀请失败 {len(usernames)} 个用户: {errors}")
        print(f"⚠️  Session {session_name} 邀请失败 {len(usernames)} 个用户")
    
    async def _on_progress_update(self, session_name: str, result: InviteResult, total_invited: int):
        """进度更新回调"""
        if self.invite_manager:
            target_count = self.invite_manager.config.total_invite_count
            progress = (total_invited / target_count) * 100 if target_count > 0 else 0
            print(f"📈 总进度: {total_invited}/{target_count} ({progress:.1f}%)")
    
    async def initialize_sessions(self) -> Dict[str, TelegramClient]:
        """初始化所有Session，返回 {session_name: client} 映射"""
        try:
            self.logger.info("初始化邀请Session...")
            print("🔧 初始化邀请Session...")

            clients: Dict[str, TelegramClient] = {}

            # 使用当前已激活的会话（由外部提前启动）
            active_names = self.session_manager.get_active_sessions()

            # 若外部未启动，则尝试按数据库记录启动
            if not active_names:
                active_names = await self.session_manager.start_all_sessions()

            # 从文件加载需要跳过的PeerFlood会话，并加入排除列表
            try:
                peer_flooded = self._load_peer_flooded_sessions()
                if peer_flooded:
                    self.excluded_sessions |= peer_flooded
                    self.logger.info(f"跳过PeerFlood会话: {sorted(peer_flooded)}")
            except Exception as e:
                self.logger.debug(f"加载PeerFlood会话列表失败，继续执行: {e}")

            # 获取可用客户端并检查连接状态
            print(f"\n🔍 检查邀请会话连接状态 (共{len(active_names)}个):")

            for name in list(active_names):
                try:
                    client = await self.session_manager.get_client(name)
                    if client:
                        is_connected = client.is_connected()
                        status = "✅ 已连接" if is_connected else "❌ 未连接"
                        print(f"📱 {name}: {status}")
                        if is_connected:
                            clients[name] = client
                        else:
                            self.logger.warning(f"Session {name} 未连接，跳过")
                    else:
                        print(f"📱 {name}: ❌ 客户端创建失败")
                        self.logger.warning(f"Session {name} 客户端创建失败，跳过")
                except Exception as e:
                    print(f"📱 {name}: ❌ 检查失败 - {e}")
                    self.logger.warning(f"Session {name} 检查失败: {e}")
            print("-" * 60)
            print(f"✅ 可用邀请会话: {len(clients)} 个")

            # 过滤被排除的session
            if self.excluded_sessions:
                for name in list(clients.keys()):
                    if name in self.excluded_sessions:
                        await self.session_manager.disconnect_session(name)
                        del clients[name]
                        self.logger.info(f"已排除用于拉人的session: {name}")

            if not clients:
                self.logger.error("没有可用的Session进行邀请")
                print("❌ 没有可用的Session进行邀请")
                return {}

            self.logger.info(f"成功初始化 {len(clients)} 个Session")
            print(f"✅ 成功初始化 {len(clients)} 个Session")

            return clients

        except Exception as e:
            self.logger.error(f"初始化Session失败: {str(e)}")
            print(f"❌ 初始化Session失败: {str(e)}")
            return {}
    
    async def start_invite_campaign(self, 
                                  target_group: str,
                                  total_invite_count: int,
                                  invite_per_session: int = 50,
                                  batch_size: int = 5,
                                  min_delay: float = 30.0,
                                  max_delay: float = 60.0,
                                  invite_deply: float =10.0,
                                  ) -> Dict[str, InviteResult]:
        """开始邀请活动"""
        if self.is_running:
            raise RuntimeError("邀请活动已在运行")
        
        try:
            if not self._is_invite_enabled():
                self.logger.warning("邀请总开关关闭（INVITE_ENABLED=false），跳过本次活动")
                print("⏹️  INVITE_ENABLED=false，邀请任务未执行")
                return {}

            self.is_running = True
            
            print("🎯 开始群组邀请活动")
            print("=" * 60)
            print(f"目标群组: {target_group}")
            print(f"目标邀请数: {total_invite_count}")
            print(f"每Session邀请数: {invite_per_session}")
            print(f"批次大小: {batch_size}")
            print(f"延迟范围: {min_delay}-{max_delay}秒")
            print()
            
            # 初始化Session
            clients = await self.initialize_sessions()
            if not clients:
                return {}
            
            # 创建邀请配置（用于单次调用只拉取1人时的基准配置）
            base_invite_config = InviteConfig(
                target_group=target_group,
                total_invite_count=total_invite_count,
                invite_per_session=invite_per_session,
                batch_size=batch_size,
                min_delay=min_delay,
                max_delay=max_delay,
                invite_deply=invite_deply
            )
            
            # 确保加载配置（用于 GroupInviter 内部读取 admin_session_name/admin_rank）
            try:
                from invite_config_loader import get_invite_config_loader
                _loader = get_invite_config_loader()
                _loader.load_config()
            except Exception as e:
                self.logger.debug(f"加载邀请配置失败，继续使用当前内存配置: {e}")

            # 创建邀请管理器
            self.invite_manager = self.create_invite_manager(base_invite_config)
            
            # 开始邀请（逐 session 执行）
            self.logger.info("开始执行邀请...")

            # 加载用户名
            from group_inviter import UserManager
            user_manager = self.invite_manager.user_manager
            if not user_manager.load_usernames():
                self.logger.error("加载用户名失败")
                return {}

            results: Dict[str, InviteResult] = {}
            total_invited = 0
            consecutive_failures = 0
            peer_flood_hits = 0
            max_consecutive_failures = max(
                1,
                int(getattr(env_config, "invite_circuit_max_consecutive_failures", 5))
            )
            max_peer_flood_hits = max(
                1,
                int(getattr(env_config, "invite_circuit_max_peer_flood_hits", 1))
            )

            # 读取会话间延迟设置
            settings = (self.config or {}).get('invite_settings', {}) if isinstance(self.config, dict) else {}
            

            # 会话名称列表（轮转）
            session_order = list(clients.keys())
            peer_flooded: Set[str] = set()
            session_ip_map: Dict[str, str] = {}

            # 读取限速配置（账号/IP/时间窗）
            rate_limit_cfg = settings.get('rate_limit', {}) if isinstance(settings, dict) else {}
            rate_limit_enabled = bool(rate_limit_cfg.get('enabled', True))
            limiter = InviteRateLimiter(
                window_seconds=int(rate_limit_cfg.get('window_seconds', 3600)),
                max_per_session=int(rate_limit_cfg.get('max_per_session', 20)),
                max_per_ip=int(rate_limit_cfg.get('max_per_ip', 50)),
                max_global=int(rate_limit_cfg.get('max_global', 300)),
            )

            # 尽量按 session 读取 login_ip；缺失时回退到 session 维度 key
            try:
                from database_manager import database_manager
                if database_manager and session_order:
                    placeholders = ",".join(["%s"] * len(session_order))
                    sql = f"SELECT telephone, login_ip FROM telegram_sessions WHERE telephone IN ({placeholders})"
                    rows = database_manager.execute_query(sql, tuple(session_order)) or []
                    for row in rows:
                        tel = (row.get('telephone') or '').strip()
                        if not tel:
                            continue
                        lip = (row.get('login_ip') or '').strip()
                        session_ip_map[tel] = lip if lip else f"session:{tel}"
            except Exception as e:
                self.logger.warning(f"读取 session login_ip 失败，将回退到 session 维度限速: {e}")

            for s in session_order:
                if s not in session_ip_map:
                    session_ip_map[s] = f"session:{s}"

            if rate_limit_enabled:
                self.logger.info(
                    f"限速已启用: window={limiter.window_seconds}s, "
                    f"per_session={limiter.max_per_session}, per_ip={limiter.max_per_ip}, global={limiter.max_global}"
                )
                log_event(
                    self.logger,
                    "invite_rate_limit_enabled",
                    window_seconds=limiter.window_seconds,
                    max_per_session=limiter.max_per_session,
                    max_per_ip=limiter.max_per_ip,
                    max_global=limiter.max_global,
                    target_group=target_group,
                )

            # 轮转邀请：每次每个session仅邀请1人，然后切到下一个session
            while total_invited < total_invite_count and session_order:
                if not self._is_invite_enabled():
                    self.logger.warning("检测到 INVITE_ENABLED=false，停止当前邀请活动")
                    break

                invited_in_round = 0
                for session_name in list(session_order):
                    if total_invited >= total_invite_count:
                        break
                    if not self._is_invite_enabled():
                        self.logger.warning("检测到 INVITE_ENABLED=false，终止后续会话邀请")
                        break

                    if rate_limit_enabled:
                        ip_key = session_ip_map.get(session_name, f"session:{session_name}")
                        allowed, reason = limiter.allow(session_name, ip_key)
                        if not allowed:
                            self.logger.warning(
                                f"Session {session_name} 触发邀请限速并跳过本轮: {reason} (ip={ip_key})"
                            )
                            log_event(
                                self.logger,
                                "invite_rate_limited",
                                level=logging.WARNING,
                                session_name=session_name,
                                proxy_ip=ip_key,
                                target_group=target_group,
                                reason=reason,
                            )
                            continue

                    # 为本次调用构造仅邀请1人的配置
                    single_invite_config = InviteConfig(
                        target_group=base_invite_config.target_group,
                        total_invite_count=base_invite_config.total_invite_count,
                        invite_per_session=1,
                        batch_size=1,
                        min_delay=base_invite_config.min_delay,
                        max_delay=base_invite_config.max_delay,
                        retry_attempts=base_invite_config.retry_attempts,
                        flood_wait_multiplier=base_invite_config.flood_wait_multiplier
                    )
                    log_event(
                        self.logger,
                        "invite_session_switch",
                        session_name=session_name,
                        proxy_ip=session_ip_map.get(session_name),
                        target_group=target_group,
                        total_invited=total_invited,
                        total_target=total_invite_count,
                    )

                    result = await self.invite_manager.invite_with_session(session_name, single_invite_config)
                    # 合并结果
                    if session_name not in results:
                        results[session_name] = result
                    else:
                        agg = results[session_name]
                        agg.success_count += result.success_count
                        agg.failed_count += result.failed_count
                        agg.blocked_count += result.blocked_count
                        agg.privacy_restricted_count += result.privacy_restricted_count
                        agg.banned_count += result.banned_count
                        agg.flood_wait_count += result.flood_wait_count
                        if result.errors:
                            (agg.errors or []).extend(result.errors)

                    total_invited += result.success_count
                    invited_in_round += result.success_count
                    if result.success_count > 0:
                        log_event(
                            self.logger,
                            "invite_success",
                            session_name=session_name,
                            proxy_ip=session_ip_map.get(session_name),
                            target_group=target_group,
                            success_count=result.success_count,
                            failed_count=result.failed_count,
                        )
                    if result.success_count > 0:
                        consecutive_failures = 0
                    elif result.failed_count > 0 or result.errors:
                        consecutive_failures += 1
                        self.logger.warning(
                            f"连续失败计数: {consecutive_failures}/{max_consecutive_failures} (session={session_name})"
                        )
                    
                    # 错误处理与PeerFlood
                    if result.errors:
                        self.logger.warning(f"Session {session_name} 出现错误: {result.errors}")
                        log_event(
                            self.logger,
                            "invite_failed",
                            level=logging.WARNING,
                            session_name=session_name,
                            proxy_ip=session_ip_map.get(session_name),
                            target_group=target_group,
                            errors=result.errors,
                            failed_count=result.failed_count,
                        )
                        
                        if any('PeerFlood' in e or 'PEER_FLOOD' in e for e in result.errors):
                            peer_flood_hits += 1
                            peer_flooded.add(session_name)
                            #todo 如果是 PeerFlood,更新表telegram_sessions invite_status=2,flood_time=now()
                            from database_manager import database_manager
                            if database_manager:
                                database_manager.execute_update(
                                    "UPDATE telegram_sessions SET invite_status = 2, flood_time = UNIX_TIMESTAMP() WHERE telephone = %s", (session_name,)
                                )
                            try:
                                await self.session_manager.disconnect_session(session_name)
                            except Exception as e:
                                self.logger.debug(f"断开PeerFlood会话失败（忽略）: {e}")
                            try:
                                self._append_peer_flooded_session(session_name)
                                self.excluded_sessions.add(session_name)
                            except Exception as e:
                                self.logger.debug(f"记录PeerFlood会话失败（忽略）: {e}")
                            self.logger.warning(f"Session {session_name} 触发PeerFlood，已断开并从轮转中移除")
                            log_event(
                                self.logger,
                                "risk_peer_flood_hit",
                                level=logging.WARNING,
                                session_name=session_name,
                                proxy_ip=session_ip_map.get(session_name),
                                target_group=target_group,
                            )
                            try:
                                session_order.remove(session_name)
                            except Exception as e:
                                self.logger.debug(f"从轮转列表移除会话失败（忽略）: {e}")
                            self.logger.warning(
                                f"PeerFlood 命中计数: {peer_flood_hits}/{max_peer_flood_hits}"
                            )

                    if consecutive_failures >= max_consecutive_failures:
                        self.logger.error(
                            f"触发熔断：连续失败达到阈值 {consecutive_failures}/{max_consecutive_failures}，已自动停邀"
                        )
                        session_order.clear()
                        break

                    if peer_flood_hits >= max_peer_flood_hits:
                        self.logger.error(
                            f"触发熔断：PeerFlood 命中达到阈值 {peer_flood_hits}/{max_peer_flood_hits}，已自动停邀"
                        )
                        session_order.clear()
                        break

                    # 会话间延迟
                    if total_invited < total_invite_count and session_order:
                        
                        self.logger.info(f"等待 {invite_deply:.1f} 秒后由下一个session继续...")
                        await asyncio.sleep(invite_deply)

                # 全部会话在本轮都被限速，避免空转占用CPU
                if invited_in_round == 0 and rate_limit_enabled and session_order and total_invited < total_invite_count:
                    await asyncio.sleep(1.0)

            self.logger.info(f"邀请完成: 总共邀请 {total_invited} 个用户")
            return results
            
        except Exception as e:
            self.logger.error(f"邀请活动失败: {str(e)}")
            print(f"❌ 邀请活动失败: {str(e)}")
            return {}
        
        finally:
            self.is_running = False
    
    async def stop_invite_campaign(self):
        """停止邀请活动"""
        if not self.is_running:
            return
        
        self.logger.info("停止邀请活动")
        print("🛑 停止邀请活动...")
        
        self.is_running = False
        
        # 断开所有Session
        await self.session_manager.disconnect_all()

    def _load_peer_flooded_sessions(self) -> Set[str]:
        """从文件加载已标记为PeerFlood的session名称集合"""
        sessions: Set[str] = set()
        try:
            if self.peer_flooded_file.exists():
                with open(self.peer_flooded_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        name = (line or '').strip()
                        if name:
                            sessions.add(name)
        except Exception:
            self.logger.debug("读取PeerFlood文件失败，返回空集合")
        return sessions

    def _append_peer_flooded_session(self, session_name: str):
        """将触发PeerFlood的session名称追加写入文件（去重）"""
        try:
            existing = self._load_peer_flooded_sessions()
            if session_name in existing:
                return
            with open(self.peer_flooded_file, 'a', encoding='utf-8') as f:
                f.write(f"{session_name}\n")
        except Exception:
            self.logger.debug(f"写入PeerFlood文件失败: {session_name}")
    
    async def cleanup(self):
        """清理协调器状态与连接资源。"""
        try:
            self.logger.info("邀请协调器清理资源...")
            self.is_running = False
            self.invite_manager = None
            self.current_campaign = None
            self.excluded_sessions.clear()
            await self.session_manager.disconnect_all()
            self.logger.info("邀请协调器资源清理完成")
        except Exception as e:
            self.logger.error(f"邀请协调器清理资源时出错: {e}")
    
    def get_status(self) -> Dict[str, Any]:
        """获取状态信息"""
        session_status = self.session_manager.get_all_status()
        
        status = {
            'is_running': self.is_running,
            'session_count': len(session_status),
            'connected_sessions': sum(1 for s in session_status.values() if s.status == 'connected'),
            'current_campaign': self.current_campaign
        }
        
        if self.invite_manager:
            invite_stats = self.invite_manager.get_statistics()
            status.update(invite_stats)
        
        return status
    
    def print_status_report(self):
        """打印状态报告"""
        status = self.get_status()
        
        print("\n📊 邀请协调器状态报告")
        print("=" * 50)
        print(f"运行状态: {'🟢 运行中' if status['is_running'] else '🔴 已停止'}")
        print(f"Session总数: {status['session_count']}")
        print(f"已连接Session: {status['connected_sessions']}")
        
        if self.invite_manager:
            print("\n📈 邀请活动统计:")
            self.invite_manager.print_statistics()
        
        # Session详细状态
        print("\n📱 Session状态:")
        self.session_manager.print_status_report()

class InviteCommandHandler:
    """邀请命令处理器 - 处理邀请相关的命令行操作"""
    
    def __init__(self, coordinator: InviteCoordinator):
        self.coordinator = coordinator
        self.logger = logging.getLogger(f"{__name__}.InviteCommandHandler")

# 工厂函数
def create_invite_coordinator(api_id: int, api_hash: str, sessions_dir: str = 'sessions') -> InviteCoordinator:
    """创建邀请协调器实例"""
    return InviteCoordinator(
        config={
            'api_id': api_id,
            'api_hash': api_hash,
            'sessions_dir': sessions_dir,
        }
    )
