#!/usr/bin/env python3
"""
Telegram群组邀请主程序
支持多会话并发邀请，自动处理各种错误和限制
"""

import asyncio
import logging
import os
import signal
import sys
import time
import random
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from invite_coordinator import InviteCoordinator
from session_manager import init_session_manager
from database_manager import DatabaseManager
from env_config import env_config
from invite_config_loader import get_invite_config_loader
from invite_daily_metrics import InviteDailyMetricsReporter

# 配置日志
logging.basicConfig(
    level=getattr(logging, env_config.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('invite.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class InviteDaemon:
    """邀请守护进程"""
    
    def __init__(self):
        self.coordinator = None
        self.running = False
        self.config_file = Path('config.json')
        self.config = self._load_config()
        # 干跑模式：不连接session，不实际发起加群，仅执行分配与参数计算
        self.dry_run = ('--dry-run' in sys.argv)
        
        # 设置信号处理
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _is_invite_enabled(self) -> bool:
        """读取人工总开关，支持运行时热更新"""
        try:
            from dotenv import load_dotenv
            load_dotenv(override=True)
        except Exception:
            pass
        return bool(getattr(env_config, "invite_enabled", True))
    
    def _load_config(self) -> dict:
        """统一配置入口：env > config.json > default"""
        try:
            config_loader = get_invite_config_loader(str(self.config_file))
            config = config_loader.get_resolved_config_data()
            logger.info("邀请配置加载成功（env > config.json > default）")
            return config
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            return {}
    
    def _get_campaign_delay_range(self) -> tuple:
        """从数据库 t_invite_rules 获取 min_deply/max_deply 作为延迟区间"""
        try:
            from database_manager import database_manager
            if database_manager:
                rows = database_manager.execute_query(
                    "SELECT min_deply, max_deply FROM t_invite_rules LIMIT 1"
                )
                if rows:
                    md = rows[0].get('min_deply')
                    xd = rows[0].get('max_deply')
                    if md is not None and xd is not None:
                        min_delay = float(md)
                        max_delay = float(xd)
                        if max_delay < min_delay:
                            max_delay = min_delay
                        return (min_delay, max_delay)
        except Exception:
            pass
        # 兜底默认
        return (30, 60)
    
    def _signal_handler(self, signum, frame):
        """信号处理函数"""
        logger.info(f"收到信号 {signum}，正在停止...")
        self.running = False
        # 强制退出程序
        import os
        os._exit(0)
    
    async def start_sessions(self) -> List[str]:
        """启动所有会话 - 从数据库获取status=1的手机号码，匹配session文件"""
        logger.info("正在启动会话...")
        
        try:
            # 初始化数据库管理器
            database_manager = DatabaseManager()
            
            # 使用session_manager的新逻辑：从数据库获取status=1的手机号码
            self.session_manager = init_session_manager(database_manager=database_manager)
            active_sessions = await self.session_manager.start_all_sessions()
            
            if not active_sessions:
                logger.error("没有可用的会话")
                return []
            
            logger.info(f"成功启动 {len(active_sessions)} 个会话")
            return active_sessions
            
        except Exception as e:
            logger.error(f"启动会话失败: {e}")
            return []
    
    async def run_invite_campaign(self):
        """运行拉人流程：将数据库中的用户邀请进目标群组"""
        logger.info("开始拉人流程...")
        
        try:
            if not self._is_invite_enabled():
                logger.warning("邀请总开关关闭（INVITE_ENABLED=false），跳过本轮邀请")
                return

            # 管理员会话改为“按群获取”：每个群使用 t_invite_group.admin_id 关联 telegram_sessions.id 得到管理员手机号
            # 这里不再全局强制要求管理员，按群时再判断、记录
            admin_session = None

            # 正常模式：先尝试启动（或补充启动）数据库中的可用会话，确保新加入的会话被纳入
            if not self.dry_run:
                try:
                    freshly_active = await self.session_manager.start_all_sessions()
                    logger.info(f"已刷新会话，当前可用会话数: {len(freshly_active)}")
                except Exception as _ref_e:
                    logger.warning(f"刷新会话列表失败: {_ref_e}")

            # 预取当前已连接会话集合，后续按群做交集（干跑模式下为空集合）
            connected_sessions = set(self.session_manager.get_active_sessions()) if not self.dry_run else set()
            
            # 检查邀请会话的连接状态
            print("\n🔍 检查邀请会话连接状态:")
            print("-" * 50)
            for session_id in connected_sessions:
                try:
                    client = await self.session_manager.get_client(session_id)
                    if client:
                        is_connected = client.is_connected()
                        print(f"📱 {session_id}: {'✅ 已连接' if is_connected else '❌ 未连接'}")
                    else:
                        print(f"📱 {session_id}: ❌ 客户端创建失败")
                except Exception as e:
                    print(f"📱 {session_id}: ❌ 检查失败 - {e}")
            print("-" * 50)
            
            # 初始化邀请会话列表占位，避免未赋值引用
            invite_sessions = []
            # 读取目标群与参数：多群模式
            # 1) 从 t_invite_group(status=1) 读取多条群组: id, url, total_invite_count
            groups = []
            try:
                from database_manager import database_manager
                if database_manager:
                    sql_group = "SELECT id, url, total_invite_count FROM t_invite_group WHERE status = 1"
                    groups = database_manager.execute_query(sql_group) or []
            except Exception as e:
                logger.error(f"读取目标群组失败: {e}")

            # 2) 从 t_invite_rules 读取 min_delay/max_delay 以及 limit（其余参数保持从配置读取）
            min_delay = None
            max_delay = None
            batch_size = None
            limit_per_session = None
            invite_deply = 10.0
            try:
                from database_manager import database_manager
                if database_manager:
                    sql_rules = "SELECT min_deply, max_deply, `limit`, max_invite,invite_deply FROM t_invite_rules LIMIT 1"
                    rule_rows = database_manager.execute_query(sql_rules)
                    if rule_rows:
                        # 兜底转换
                        md = rule_rows[0].get('min_deply')
                        xd = rule_rows[0].get('max_deply')
                        bs = rule_rows[0].get('batch_size')
                        lp = rule_rows[0].get('limit')
                        lmax = rule_rows[0].get('max_invite')
                        idp = rule_rows[0].get('invite_deply')
                        if md is not None:
                            min_delay = float(md)
                        if xd is not None:
                            max_delay = float(xd)
                        if bs is not None:
                            batch_size = int(bs)
                        if lp is not None:
                            limit_per_session = int(lp)
                        if idp is not None:
                            invite_deply = float(idp)
                        elif lmax is not None:
                            limit_per_session = int(lmax)
            except Exception as e:
                logger.error(f"读取邀请规则失败: {e}")
            
            # 必须提供有效的 min_delay/max_delay，不再使用代码默认
            if min_delay is None or max_delay is None:
                logger.error("邀请规则未配置或不完整（需要 t_invite_rules.status=1 的 min_delay 与 max_delay）")
                return
            if max_delay < min_delay:
                logger.error(f"邀请规则配置错误：max_delay({max_delay}) < min_delay({min_delay})")
                return

            # 按群逐一处理
            from database_manager import database_manager
            for grp in groups:
                if not self._is_invite_enabled():
                    logger.warning("运行中检测到 INVITE_ENABLED=false，终止剩余群组邀请")
                    break

                target_group_id = grp.get('id')
                target_group = (grp.get('url') or '').strip()
                total_invite_count = int(grp.get('total_invite_count') or 0)
                if not target_group or total_invite_count <= 0:
                    logger.warning(f"跳过无效群组: id={target_group_id} url={target_group} total={total_invite_count}")
                    continue

                # 获取本群管理员（根据 admin_id 引用 telegram_sessions.id）
                group_admin_session = None
                try:
                    admin_rows = database_manager.execute_query(
                        (
                            "SELECT s.telephone FROM telegram_sessions s "
                            "JOIN t_invite_group g ON g.admin_id = s.id "
                            "WHERE g.id = %s LIMIT 1"
                        ),
                        (target_group_id,)
                    )
                    if admin_rows:
                        group_admin_session = (admin_rows[0].get('telephone') or '').strip()
                except Exception:
                    pass

                # 打印本群组上下文信息（目标群与管理员）
                logger.info(f"[GROUP] 目标群: {target_group} (id={target_group_id}) 管理员: {group_admin_session or '未设置'}")
                # 校验管理员会话（无论是否干跑都打印，便于排查）
                try:
                    logger.info("[GROUP] 管理员会话校验开始")
                    if group_admin_session:
                        admin_session_path = Path(env_config.session_directory) / f"{group_admin_session}.session"
                        if admin_session_path.exists():
                            logger.info(f"[GROUP] 管理员会话可用: {group_admin_session} -> {admin_session_path}")
                        else:
                            logger.warning(f"[GROUP] 管理员会话文件不存在: {admin_session_path}")
                    else:
                        logger.warning("[GROUP] 管理员会话未设置，跳过管理员校验")
                except Exception as _adm_chk_err:
                    logger.warning(f"[GROUP] 管理员会话校验异常: {_adm_chk_err}")

                # 获取该群对应会话
                db_sessions = database_manager.execute_query(
                    (
                        "SELECT s.telephone FROM telegram_sessions s "
                        "JOIN t_invite_group g ON g.id = s.group_id "
                        "WHERE s.status = 1 AND s.group_id = %s AND g.status = 1"
                    ),
                    (target_group_id,)
                )
                logger.info(f"群组 {target_group} 对应ID: {target_group_id}")
                group_sessions = [row.get('telephone','').strip() for row in (db_sessions or []) if row.get('telephone')]
                if not group_sessions:
                    logger.warning(f"群组 {target_group} 无可用会话，已跳过")
                    continue

                # 排除本群管理员
                invite_sessions = [s for s in group_sessions if s and s != group_admin_session]
                if not invite_sessions:
                    logger.warning(f"群组 {target_group} 无普通会话，已跳过")
                    continue

                # 正常模式：仅使用已连接的会话
                if not self.dry_run:
                    invite_sessions = [s for s in invite_sessions if s in connected_sessions]
                    if not invite_sessions:
                        logger.warning(f"群组 {target_group} 无已连接的普通会话，已跳过")
                        continue

                # 打印本群将参与邀请的会话列表
                try:
                    logger.info(f"[GROUP] 使用邀请会话({len(invite_sessions)}): {', '.join(invite_sessions)}")
                except Exception:
                    pass

                # 每群的“会话数量”作为 invite_per_session 基数（沿用现有语义）
                invite_per_session_group = len(invite_sessions)

                if self.dry_run:
                    # 干跑：仅模拟分配
                    q_candidates = (
                        "SELECT id, username FROM t_invite_users "
                        "WHERE (status = 0 OR status IS NULL) ORDER BY id ASC LIMIT %s"
                    )
                    candidates = database_manager.execute_query(q_candidates, (total_invite_count,)) or []
                    random.shuffle(candidates)
                    preview = {tel: [] for tel in invite_sessions}
                    if limit_per_session and limit_per_session > 0:
                        i = 0
                        full = set()
                        for cand in candidates:
                            if len(full) == len(invite_sessions):
                                break
                            attempts = 0
                            while attempts < len(invite_sessions):
                                tel = invite_sessions[i % len(invite_sessions)]
                                i += 1
                                attempts += 1
                                if len(preview[tel]) < limit_per_session:
                                    preview[tel].append(cand['username'])
                                    if len(preview[tel]) >= limit_per_session:
                                        full.add(tel)
                                    break
                    else:
                        for i, cand in enumerate(candidates):
                            tel = invite_sessions[i % len(invite_sessions)]
                            preview[tel].append(cand['username'])

                    logger.info(f"[DRY-RUN] 群组: {target_group} 会话: {len(invite_sessions)} 上限: {limit_per_session} 目标数: {total_invite_count}")
                    for idx, tel in enumerate(invite_sessions, 1):
                        users = preview[tel]
                        logger.info(f"  [{idx}] {tel} -> 目标群: {target_group}, 预分配 {len(users)} 人 示例: {', '.join(users[:10]) if users else ''}")

                    # 干跑后将分配的用户标记写回数据库：is_invited=1（若列不存在则回退为 is_invite=1）
                    try:
                        # 汇总被分配的用户名单
                        assigned_usernames = []
                        for tel, users in preview.items():
                            assigned_usernames.extend([u for u in users if u])

                        if assigned_usernames:
                            def _chunk(items, size):
                                buf = []
                                for it in items:
                                    buf.append(it)
                                    if len(buf) >= size:
                                        yield buf
                                        buf = []
                                if buf:
                                    yield buf

                            total_updated = 0
                            for batch in _chunk(assigned_usernames, 200):
                                placeholders = ",".join(["%s"] * len(batch))
                                # 优先尝试 is_invited 字段
                                sql_update_invited = (
                                    f"UPDATE t_invite_users SET is_invited = 1 WHERE username IN ({placeholders})"
                                )
                                affected = database_manager.execute_update(sql_update_invited, tuple(batch))
                                if affected == 0:
                                    # 回退尝试 is_invite 字段
                                    sql_update_invite = (
                                        f"UPDATE t_invite_users SET is_invite = 1 WHERE username IN ({placeholders})"
                                    )
                                    affected = database_manager.execute_update(sql_update_invite, tuple(batch))
                                total_updated += int(affected or 0)
                            logger.info(f"[DRY-RUN] 已标记分配用户 is_invited=1 数量: {total_updated}")
                        else:
                            logger.info("[DRY-RUN] 无分配用户需要写回标记")
                    except Exception as e:
                        logger.error(f"[DRY-RUN] 写回分配标记失败: {e}")
                else:
                    # 实际执行
                    self.coordinator = InviteCoordinator(
                        config=self.config,
                        session_manager=self.session_manager
                    )
                    self.coordinator.set_excluded_sessions([admin_session])
                    # 打印会话与目标群的映射信息
                    for idx, tel in enumerate(invite_sessions, 1):
                        logger.info(f"[RUN] Session {idx}: {tel} -> 目标群: {target_group}")
                    await self.coordinator.start_invite_campaign(
                        target_group=target_group,
                        total_invite_count=total_invite_count,
                        invite_per_session=invite_per_session_group,
                        batch_size=batch_size,
                        min_delay=min_delay,
                        max_delay=max_delay,
                        invite_deply=invite_deply
                    )
            # 多群完成后输出当日汇总指标
            try:
                from database_manager import database_manager
                if database_manager:
                    reporter = InviteDailyMetricsReporter(database_manager)
                    report = reporter.build_report()
                    report_file = reporter.save_report(report)
                    logger.info(
                        "[DAILY_METRICS] 日期=%s 总数=%s 成功=%s 失败=%s 成功率=%s%% 平均延迟=%sms P95延迟=%sms 分类=%s 文件=%s",
                        report.get("date"),
                        report.get("total_count"),
                        report.get("success_count"),
                        report.get("failed_count"),
                        report.get("success_rate"),
                        report.get("latency", {}).get("avg_ms"),
                        report.get("latency", {}).get("p95_ms"),
                        report.get("failure_breakdown"),
                        str(report_file)
                    )
                else:
                    logger.warning("[DAILY_METRICS] 数据库管理器不可用，跳过日汇总")
            except Exception as metrics_err:
                logger.warning(f"[DAILY_METRICS] 生成日汇总失败: {metrics_err}")

            # 多群完成
            return
            
        except Exception as e:
            logger.error(f"邀请活动失败: {e}")
            import traceback
            traceback.print_exc()
    
    async def monitor_and_restart(self):
        """监控并重启邀请活动"""
        while self.running:
            try:
                logger.info("开始新的邀请活动")
                await self.run_invite_campaign()
                
                # 检查是否需要继续运行
                if not self.running:
                    break
                
                # 等待一段时间后重新开始（使用配置的 min_delay/max_delay 区间），每1秒检查一次信号
                min_d, max_d = self._get_campaign_delay_range()
                wait_time = int(random.uniform(min_d, max_d))
                logger.info(f"等待 {wait_time} 秒后重新开始 (区间 {min_d}-{max_d})...")
                
                for _ in range(wait_time):
                    if not self.running:
                        break
                    await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"邀请活动出错: {e}")
                # 出错后等待，但也要检查信号
                for _ in range(60):
                    if not self.running:
                        break
                    await asyncio.sleep(1)
    
    async def run(self):
        """运行守护进程"""
        logger.info("启动邀请守护进程...")
        self.running = True
        
        try:
            # 启动会话（干跑模式下跳过实际连接）
            if not self.dry_run:
                active_sessions = await self.start_sessions()
                if not active_sessions:
                    logger.error("没有可用的会话，退出")
                    return
            
            # 运行监控循环
            await self.monitor_and_restart()
            
        except Exception as e:
            logger.error(f"守护进程运行失败: {e}")
        finally:
            await self.cleanup()
    
    async def cleanup(self):
        """清理资源"""
        logger.info("正在清理资源...")
        
        try:
            # 停止协调器（带超时）
            if self.coordinator and hasattr(self.coordinator, 'cleanup'):
                try:
                    await asyncio.wait_for(self.coordinator.cleanup(), timeout=10.0)
                except asyncio.TimeoutError:
                    logger.warning("协调器清理超时")
                except Exception as e:
                    logger.error(f"协调器清理出错: {e}")
            
            # 断开所有会话（带超时）
            try:
                if hasattr(self, 'session_manager'):
                    await asyncio.wait_for(self.session_manager.disconnect_all(), timeout=15.0)
            except asyncio.TimeoutError:
                logger.warning("会话断开超时")
            except Exception as e:
                logger.error(f"会话断开出错: {e}")
            
            logger.info("资源清理完成")
            
        except Exception as e:
            logger.error(f"清理资源时出错: {e}")

def print_status():
    """打印状态信息"""
    def _query_count_with_fallback(database_manager, sql_candidates):
        """按候选SQL顺序执行，返回第一条成功结果"""
        last_error = None
        for sql in sql_candidates:
            try:
                result = database_manager.execute_query(sql)
                if result:
                    return result[0].get('count', 0), None
                return 0, None
            except Exception as e:
                last_error = e
                continue
        return None, last_error

    print("\n📊 邀请系统状态:")
    print("-" * 50)
    
    # 检查配置文件
    config_file = Path('config.json')
    if config_file.exists():
        print(f"✅ 配置文件: {config_file}")
    else:
        print(f"❌ 配置文件不存在: {config_file}")
    
    # 检查会话目录
    sessions_dir = Path(env_config.session_directory)
    if sessions_dir.exists():
        session_files = list(sessions_dir.glob("*.session"))
        print(f"✅ 会话目录: {sessions_dir} ({len(session_files)} 个会话文件)")
    else:
        print(f"❌ 会话目录不存在: {sessions_dir}")
    
    # 检查数据库中的会话状态
    try:
        from database_manager import database_manager
        if database_manager.get_connection():
            # 查询status=1的会话数量
            sql = "SELECT COUNT(*) as count FROM telegram_sessions WHERE status = 1"
            result = database_manager.execute_query(sql)
            if result:
                active_count = result[0].get('count', 0)
                print(f"✅ 数据库活跃会话: {active_count} 个 (status=1)")
            
            # 查询管理员会话数量
            sql = "SELECT COUNT(*) as count FROM telegram_sessions WHERE is_admin = 1 AND status = 1"
            result = database_manager.execute_query(sql)
            if result:
                admin_count = result[0].get('count', 0)
                print(f"✅ 管理员会话: {admin_count} 个")
            
            # 查询已登录会话数量
            sql = "SELECT COUNT(*) as count FROM telegram_sessions WHERE is_login = 1 AND status = 1"
            result = database_manager.execute_query(sql)
            if result:
                login_count = result[0].get('count', 0)
                print(f"✅ 已登录会话: {login_count} 个")
        else:
            print("❌ 数据库连接失败")
    except Exception as e:
        print(f"❌ 数据库查询错误: {e}")
    
    # 检查数据库连接
    try:
        from database_manager import database_manager
        if database_manager.get_connection():
            # 查询待邀请用户数量
            pending_count, pending_err = _query_count_with_fallback(
                database_manager,
                [
                    "SELECT COUNT(*) as count FROM t_invite_users WHERE (status = 0 OR status IS NULL) AND is_invited = 0",
                    "SELECT COUNT(*) as count FROM t_invite_users WHERE (status = 0 OR status IS NULL) AND is_invite = 0",
                ]
            )
            if pending_count is not None:
                print(f"✅ 数据库连接: 待邀请用户 {pending_count} 个")
            else:
                print(f"❌ 数据库连接: 待邀请用户查询失败 - {pending_err}")
        else:
            print("❌ 数据库连接: 失败")
    except Exception as e:
        print(f"❌ 数据库连接: 错误 - {e}")
    
    # 检查已邀请用户数量
    try:
        from database_manager import database_manager
        if database_manager.get_connection():
            invited_count, invited_err = _query_count_with_fallback(
                database_manager,
                [
                    "SELECT COUNT(*) as count FROM t_invite_users WHERE is_invited = 1",
                    "SELECT COUNT(*) as count FROM t_invite_users WHERE is_invite = 1",
                ]
            )
            if invited_count is not None:
                print(f"✅ 已邀请用户: {invited_count} 个")
            else:
                print(f"❌ 已邀请用户: 查询失败 - {invited_err}")
        else:
            print("❌ 已邀请用户: 无法获取")
    except Exception as e:
        print(f"❌ 已邀请用户: 错误 - {e}")
    
    print()

async def main():
    """主函数"""
    print("🚀 Telegram群组邀请系统")
    print("=" * 50)
    
    # 检查环境配置
    errors = env_config.validate_config()
    if errors:
        print("❌ 环境配置错误:")
        for error in errors:
            print(f"  - {error}")
        print("\n请检查 .env 文件配置")
        return 1

    # 启动前校验邀请配置 schema，避免运行期才失败
    try:
        config_loader = get_invite_config_loader(env_config.invite_config_file)
        if not config_loader.load_config():
            config_errors = config_loader.validate_config()
            print("❌ 邀请配置错误:")
            if config_errors:
                for error in config_errors:
                    print(f"  - {error}")
            else:
                print("  - 配置文件加载失败，请检查 config.json 格式与字段")
            return 1
    except Exception as e:
        print(f"❌ 邀请配置校验失败: {e}")
        return 1
    
    # 创建守护进程
    daemon = InviteDaemon()
    
    # 正式环境不打印状态；仅在干跑模式下打印状态
    if daemon.dry_run:
        print_status()
    
    try:
        await daemon.run()
        return 0
    except KeyboardInterrupt:
        logger.info("用户中断程序")
        return 0
    except Exception as e:
        logger.error(f"程序运行失败: {e}")
        return 1

if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n👋 程序已退出")
        sys.exit(0)
    except Exception as e:
        print(f"❌ 程序异常退出: {e}")
        sys.exit(1)

async def cleanup_all():
    """全局清理函数"""
    try:
        # 清理会话管理器
        from session_manager import get_session_manager
        session_manager = get_session_manager()
        await session_manager.disconnect_all()
        print("✅ 资源清理完成")
    except Exception as e:
        print(f"⚠️  清理时出现警告: {e}")
