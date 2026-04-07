#!/usr/bin/env python3
"""
代理管理器 - 管理IPv4代理池，实现一个session对应一个代理IP
"""

import hashlib
import logging
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass
from structured_logging import log_event

logger = logging.getLogger(__name__)


def _is_valid_mtproto_secret(secret: Optional[str]) -> bool:
    """校验 MTProto secret 是否为16字节的十六进制字符串"""
    if not secret:
        return False
    try:
        s = secret.strip()
        # 去掉可能的 0x 前缀
        if s.startswith('0x') or s.startswith('0X'):
            s = s[2:]
        # 必须是32个hex字符（16字节）
        if len(s) != 32:
            return False
        int(s, 16)
        return True
    except Exception:
        return False

@dataclass
class ProxyConfig:
    """代理配置"""
    host: str
    port: int
    username: Optional[str] = None
    password: Optional[str] = None
    proxy_type: str = "socks5"
    secret: Optional[str] = None  # MTProto代理密钥
    
    def __str__(self):
        auth = f"{self.username}:***@" if self.username else ""
        secret_info = f"#{self.secret[:8]}..." if self.secret else ""
        return f"{self.proxy_type}://{auth}{self.host}:{self.port}{secret_info}"

class ProxyManager:
    """代理管理器"""
    
    def __init__(self, database_manager=None):
        self.database_manager = database_manager
        self.proxies: List[ProxyConfig] = []
        self.session_proxy_map: Dict[str, ProxyConfig] = {}  # session -> proxy 绑定关系
        self.proxy_usage_count: Dict[str, int] = {}  # proxy -> 使用次数
        
        self._load_proxies()
    
    def _load_proxies(self):
        """加载代理列表"""
        if self.database_manager:
            # 从数据库加载代理
            self._load_proxies_from_database()
        else:
            # 没有数据库管理器，无法加载代理
            logger.warning("没有数据库管理器，无法加载代理")
    
    def _load_proxies_from_database(self):
        """从数据库加载代理列表"""
        try:
            import asyncio
            import sys
            
            # 检查是否在事件循环中（兼容Python 3.6+）
            try:
                # Python 3.7+ 使用 get_running_loop()
                if sys.version_info >= (3, 7):
                    loop = asyncio.get_running_loop()
                else:
                    # Python 3.6 使用 _get_running_loop()
                    loop = asyncio._get_running_loop()
                    if loop is None:
                        raise RuntimeError("No running event loop")
                
                # 如果在事件循环中，使用 run_in_executor
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(self._sync_load_proxies_from_db)
                    result = future.result()
            except (RuntimeError, AttributeError):
                # 没有运行的事件循环或不支持，直接同步执行
                result = self._sync_load_proxies_from_db()
            
            if result:
                logger.info(f"成功从数据库加载 {len(self.proxies)} 个代理")
            else:
                logger.warning("从数据库加载代理失败")
                
        except Exception as e:
            logger.error(f"从数据库加载代理失败: {e}")
            
    
    def _sync_load_proxies_from_db(self):
        """同步从数据库加载代理"""
        try:
            # 查询所有状态为1的代理
            query = "SELECT id, host, port, username, password, type, secret FROM t_proxy WHERE status = 1"
            results = self.database_manager.execute_query(query)
            
            if not results:
                logger.warning("数据库中没有可用的代理")
                return False
            
            self.proxies.clear()
            self.proxy_usage_count.clear()
            
            for row in results:
                try:
                    proxy = ProxyConfig(
                        host=row['host'],
                        port=int(row['port']),
                        username=row['username'] if row['username'] else None,
                        password=row['password'] if row['password'] else None,
                        proxy_type=row['type'].lower() if row['type'] else 'socks5',
                        secret=row['secret'] if row['secret'] else None
                    )
                    
                    # 验证IPv4地址格式
                    if self._is_valid_ipv4(proxy.host):
                        self.proxies.append(proxy)
                        self.proxy_usage_count[f"{proxy.host}:{proxy.port}"] = 0
                    else:
                        logger.warning(f"无效的IPv4地址: {proxy.host}")
                        
                except Exception as e:
                    logger.warning(f"解析代理数据失败: {row} - {e}")
            
            return True
            
        except Exception as e:
            logger.error(f"同步加载代理失败: {e}")
            return False
    
    def _parse_proxy_line(self, line: str) -> Optional[ProxyConfig]:
        """解析代理配置行"""
        parts = line.split()
        
        if len(parts) < 2:
            return None
        
        # 格式: host port [username] [password] [type] [secret]
        if len(parts) >= 2:
            host = parts[0]
            try:
                port = int(parts[1])
            except ValueError:
                return None
            
            username = parts[2] if len(parts) > 2 and parts[2] != '-' else None
            password = parts[3] if len(parts) > 3 and parts[3] != '-' else None
            proxy_type = parts[4] if len(parts) > 4 else "socks5"
            secret = parts[5] if len(parts) > 5 and parts[5] != '-' else None
            
            # 验证IPv4地址格式
            if not self._is_valid_ipv4(host):
                logger.warning(f"无效的IPv4地址: {host}")
                return None
            
            return ProxyConfig(
                host=host,
                port=port,
                username=username,
                password=password,
                proxy_type=proxy_type,
                secret=secret
            )
        
        return None
    
    def _is_valid_ipv4(self, ip: str) -> bool:
        """验证IPv4地址格式"""
        try:
            parts = ip.split('.')
            if len(parts) != 4:
                return False
            
            for part in parts:
                if not part.isdigit():
                    return False
                num = int(part)
                if num < 0 or num > 255:
                    return False
            
            return True
        except:
            return False
    
    def get_proxy_for_session(self, session_id: str) -> Optional[ProxyConfig]:
        """为指定session获取代理（优先使用已绑定的IP）"""
        # 首先检查数据库中是否有已绑定的IP
        if self.database_manager:
            try:
                # 查询该session的login_ip
                query = "SELECT login_ip FROM telegram_sessions WHERE telephone = %s AND (login_ip IS NOT NULL or login_ip != '')"
                results = self.database_manager.execute_query(query, (session_id,))
                
                if results and results[0]['login_ip']:
                    bound_ip = results[0]['login_ip']
                    
                    # 检查是否是直连模式
                    if bound_ip == "127.0.0.1":
                        logger.info(f"Session {session_id} 使用直连模式 (127.0.0.1)")
                        log_event(logger, "proxy_direct_mode", session_name=session_id, proxy_ip="127.0.0.1")
                        return None  # 返回None表示直连
                    
                    # 查找对应的代理配置
                    for proxy in self.proxies:
                        if proxy.host == bound_ip:
                            # 绑定到内存映射中
                            self.session_proxy_map[session_id] = proxy
                            # 更新使用计数
                            proxy_key = f"{proxy.host}:{proxy.port}"
                            self.proxy_usage_count[proxy_key] = self.proxy_usage_count.get(proxy_key, 0) + 1
                            logger.info(f"Session {session_id} 使用数据库绑定的代理IP: {proxy}")
                            log_event(
                                logger,
                                "proxy_session_switch",
                                session_name=session_id,
                                proxy_ip=proxy.host,
                                proxy_port=proxy.port,
                                source="db_binding",
                            )
                            return proxy
                    logger.warning(f"Session {session_id} 的绑定IP {bound_ip} 在代理池中未找到，将重新分配新代理")
                    # 清除数据库中的无效绑定IP
                    try:
                        self.database_manager.execute_update(
                            "UPDATE telegram_sessions SET login_ip = NULL WHERE telephone = %s", 
                            (session_id,)
                        )
                        logger.info(f"已清除Session {session_id} 的无效绑定IP")
                    except Exception as e:
                        logger.error(f"清除无效绑定IP失败: {e}")
            except Exception as e:
                logger.error(f"查询Session {session_id} 的绑定IP失败: {e}")
        
        # 检查内存中是否已经绑定
        if session_id in self.session_proxy_map:
            proxy = self.session_proxy_map[session_id]
            logger.info(f"Session {session_id} 使用内存绑定的代理: {proxy}")
            return proxy
        
        # 如果没有绑定，分配一个代理
        return self._allocate_proxy_for_session(session_id)
    
    def _allocate_proxy_for_session(self, session_id: str) -> Optional[ProxyConfig]:
        """为session分配代理"""
        if not self.proxies:
            logger.warning("没有可用的代理")
            return None
        
        # 获取max_ip限制
        max_ip_limit = self._get_max_ip_limit()
        
        # 查找可用的代理（使用次数未超过限制）
        available_proxies = []
        for proxy in self.proxies:
            proxy_key = f"{proxy.host}:{proxy.port}"
            current_usage = self.proxy_usage_count.get(proxy_key, 0)
            
            # 检查是否超过max_ip限制
            if max_ip_limit is None or current_usage < max_ip_limit:
                available_proxies.append(proxy)
            else:
                logger.debug(f"代理 {proxy_key} 使用次数已达上限 ({current_usage}/{max_ip_limit})")
        
        if not available_proxies:
            logger.warning(f"所有代理使用次数都已达到上限 (max_ip={max_ip_limit})")
            return None
        
        # 使用session_id的哈希值来选择代理，确保同一个session总是分配到同一个代理
        hash_value = int(hashlib.md5(session_id.encode()).hexdigest(), 16)
        proxy_index = hash_value % len(available_proxies)
        proxy = available_proxies[proxy_index]
        
        # 绑定代理到session
        self.session_proxy_map[session_id] = proxy
        self.proxy_usage_count[f"{proxy.host}:{proxy.port}"] += 1
        
        logger.info(f"为Session {session_id} 分配代理: {proxy} (使用次数: {self.proxy_usage_count[f'{proxy.host}:{proxy.port}']}/{max_ip_limit or '无限制'})")
        log_event(
            logger,
            "proxy_session_switch",
            session_name=session_id,
            proxy_ip=proxy.host,
            proxy_port=proxy.port,
            source="allocate",
        )
        return proxy

    def _get_max_ip_limit(self) -> Optional[int]:
        """从t_invite_rules表获取max_ip限制"""
        if not self.database_manager:
            logger.warning("数据库管理器不可用，无法获取max_ip限制")
            return None
        
        try:
            # 查询t_invite_rules表中的max_ip字段
            query = "SELECT max_ip FROM t_invite_rules LIMIT 1"
            results = self.database_manager.execute_query(query)
            
            if results and results[0]['max_ip'] is not None:
                max_ip = int(results[0]['max_ip'])
                logger.debug(f"从t_invite_rules获取到max_ip限制: {max_ip}")
                return max_ip
            else:
                logger.debug("t_invite_rules表中未设置max_ip限制")
                return None
                
        except Exception as e:
            logger.error(f"获取max_ip限制失败: {e}")
            return None

    def rotate_proxy_for_session(self, session_id: str) -> Optional[ProxyConfig]:
        """将 session 绑定切换到下一个代理，返回新的 ProxyConfig（用于失败重试）。"""
        if not self.proxies:
            logger.warning("没有可用的代理，无法轮换")
            return None
        
        # 获取max_ip限制
        max_ip_limit = self._get_max_ip_limit()
        
        # 找到当前索引
        current_index = None
        if session_id in self.session_proxy_map:
            current = self.session_proxy_map[session_id]
            try:
                current_index = self.proxies.index(current)
            except ValueError:
                current_index = None
        
        # 下一个索引
        next_index = 0 if current_index is None else (current_index + 1) % len(self.proxies)
        
        # 轮询一次全表，选择第一个可用的（考虑max_ip限制）
        for i in range(len(self.proxies)):
            idx = (next_index + i) % len(self.proxies)
            cand = self.proxies[idx]
            
            # 对 mtproto 校验 secret
            if cand.proxy_type.lower() == 'mtproto' and not _is_valid_mtproto_secret(cand.secret):
                continue
            
            # 检查是否超过max_ip限制
            proxy_key = f"{cand.host}:{cand.port}"
            current_usage = self.proxy_usage_count.get(proxy_key, 0)
            
            if max_ip_limit is not None and current_usage >= max_ip_limit:
                logger.debug(f"代理 {proxy_key} 使用次数已达上限 ({current_usage}/{max_ip_limit})，跳过")
                continue
            
            # 找到可用代理，进行绑定
            self.session_proxy_map[session_id] = cand
            self.proxy_usage_count[proxy_key] = current_usage + 1
            logger.info(f"轮换Session {session_id} 到代理: {cand} (使用次数: {self.proxy_usage_count[proxy_key]}/{max_ip_limit or '无限制'})")
            log_event(
                logger,
                "proxy_session_switch",
                session_name=session_id,
                proxy_ip=cand.host,
                proxy_port=cand.port,
                source="rotate",
            )
            return cand
        
        logger.warning(f"未找到可用代理进行轮换 (所有代理使用次数都已达到上限 max_ip={max_ip_limit})")
        return None
    
    def bind_proxy_to_session(self, session_id: str, proxy: ProxyConfig):
        """手动绑定代理到session"""
        self.session_proxy_map[session_id] = proxy
        self.proxy_usage_count[f"{proxy.host}:{proxy.port}"] += 1
        logger.info(f"手动绑定Session {session_id} 到代理: {proxy}")
    
    def unbind_proxy_from_session(self, session_id: str):
        """解除session的代理绑定"""
        if session_id in self.session_proxy_map:
            proxy = self.session_proxy_map[session_id]
            proxy_key = f"{proxy.host}:{proxy.port}"
            if proxy_key in self.proxy_usage_count:
                self.proxy_usage_count[proxy_key] = max(0, self.proxy_usage_count[proxy_key] - 1)
            
            del self.session_proxy_map[session_id]
            logger.info(f"解除Session {session_id} 的代理绑定")
    
    def get_telethon_proxy(self, proxy: ProxyConfig) -> Union[Tuple, Dict]:
        """转换为Telethon可用的代理格式"""
        if proxy.proxy_type.lower() == "socks5":
            try:
                import socks
                proxy_tuple = (
                    socks.SOCKS5,
                    proxy.host,
                    proxy.port,
                    True,  # rdns
                    proxy.username,
                    proxy.password
                )
                return proxy_tuple
            except ImportError:
                logger.error("未安装PySocks，无法使用SOCKS5代理")
                return None
        elif proxy.proxy_type.lower() == "http":
            try:
                import socks
                proxy_tuple = (
                    socks.HTTP,
                    proxy.host,
                    proxy.port,
                    True,  # rdns
                    proxy.username,
                    proxy.password
                )
                return proxy_tuple
            except ImportError:
                logger.error("未安装PySocks，无法使用HTTP代理")
                return None
        elif proxy.proxy_type.lower() == "mtproto":
            # MTProto代理格式 - 使用Telethon的MTProto连接
            try:
                from telethon.network import ConnectionTcpMTProxyRandomizedIntermediate
                # 校验 MTProto secret（必须为16字节的十六进制字符串）
                if not _is_valid_mtproto_secret(proxy.secret):
                    logger.error("无效的 MTProto secret，需为16字节的十六进制字符串")
                    return None
                # 返回MTProto连接配置
                # proxy参数需要是包含地址和端口的元组
                return {
                    'connection': ConnectionTcpMTProxyRandomizedIntermediate,
                    'proxy': (proxy.host, proxy.port, proxy.secret)
                }
            except ImportError:
                logger.error("Telethon版本不支持MTProto代理")
                return None
        else:
            logger.error(f"不支持的代理类型: {proxy.proxy_type}")
            return None
    
    def get_proxy_status(self) -> Dict:
        """获取代理状态信息"""
        return {
            'total_proxies': len(self.proxies),
            'bound_sessions': len(self.session_proxy_map),
            'proxy_usage': self.proxy_usage_count.copy(),
            'session_bindings': self.session_proxy_map.copy()
        }
    
    def print_status(self):
        """打印代理状态"""
        print("\n🌐 代理状态:")
        print("-" * 60)
        print(f"总代理数: {len(self.proxies)}")
        print(f"已绑定Session数: {len(self.session_proxy_map)}")
        
        if self.session_proxy_map:
            print("\nSession绑定关系:")
            for session_id, proxy in self.session_proxy_map.items():
                print(f"  📱 {session_id} -> {proxy}")
        
        if self.proxy_usage_count:
            print("\n代理使用统计:")
            for proxy_key, count in self.proxy_usage_count.items():
                print(f"  🔗 {proxy_key}: {count} 次")
        
        print()
    
    def reload_proxies(self):
        """重新加载代理列表"""
        self.proxies.clear()
        self.proxy_usage_count.clear()
        self._load_proxies()
        logger.info("代理列表已重新加载")

# 全局代理管理器实例
proxy_manager = None

def init_proxy_manager(database_manager=None):
    """初始化全局代理管理器"""
    global proxy_manager
    proxy_manager = ProxyManager(database_manager=database_manager)
    return proxy_manager

def get_proxy_manager():
    """获取全局代理管理器实例"""
    global proxy_manager
    if proxy_manager is None:
        logger.warning("代理管理器未初始化，请先调用 init_proxy_manager()")
        return None
    return proxy_manager

def get_proxy_for_session(session_id: str) -> Optional[Tuple]:
    """获取session的代理配置（Telethon格式）"""
    manager = get_proxy_manager()
    if manager is None:
        logger.warning(f"代理管理器未初始化，Session {session_id} 将使用直连模式")
        return None
    
    proxy = manager.get_proxy_for_session(session_id)
    if proxy:
        tele = manager.get_telethon_proxy(proxy)
        if tele is None and proxy.proxy_type.lower() == 'mtproto':
            # secret 无效，尝试轮换一个代理
            rotated = manager.rotate_proxy_for_session(session_id)
            if rotated:
                tele = manager.get_telethon_proxy(rotated)
        return tele
    return None

def bind_proxy_to_session(session_id: str, proxy: ProxyConfig):
    """绑定代理到session"""
    manager = get_proxy_manager()
    if manager:
        manager.bind_proxy_to_session(session_id, proxy)

def unbind_proxy_from_session(session_id: str):
    """解除session的代理绑定"""
    manager = get_proxy_manager()
    if manager:
        manager.unbind_proxy_from_session(session_id)
