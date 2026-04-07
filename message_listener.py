"""
消息监听器 - 负责消息处理、事件监听和消息路由
"""

import logging
import asyncio
import sys
from datetime import datetime
from typing import Dict, List, Optional, Callable, Any
from telethon import TelegramClient, events
from telethon.tl.types import Message, User, Chat, Channel

class MessageHandler:
    """消息处理器基类"""
    
    async def handle_message(self, session_name: str, event: events.NewMessage.Event) -> bool:
        """
        处理消息的抽象方法
        返回True表示消息已处理，False表示继续传递给下一个处理器
        """
        raise NotImplementedError

class DefaultMessageHandler(MessageHandler):
    """默认消息处理器 - 简单打印消息"""
    
    def __init__(self, message_format: str = "[{session}] [{time}] [{sender}]: {message}"):
        self.message_format = message_format
        self.logger = logging.getLogger(f"{__name__}.DefaultMessageHandler")
    
    async def handle_message(self, session_name: str, event: events.NewMessage.Event) -> bool:
        try:
            # 获取发送者信息
            sender = await event.get_sender()
            sender_name = self._get_sender_name(sender)
            
            # 获取消息内容
            message_text = event.message.text or "无文本内容"
            message_time = event.message.date.strftime('%Y-%m-%d %H:%M:%S')
            
            # 格式化并输出消息
            formatted_message = self.message_format.format(
                session=session_name,
                time=message_time,
                sender=sender_name,
                message=message_text
            )
            
            print(formatted_message)
            self.logger.info(f"Session: {session_name} - 新消息 - 发送者: {sender_name}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"处理消息时发生错误: {str(e)}")
            return False
    
    def _get_sender_name(self, sender) -> str:
        """获取发送者名称"""
        if hasattr(sender, 'username') and sender.username:
            return sender.username
        elif hasattr(sender, 'first_name') and sender.first_name:
            return sender.first_name
        elif hasattr(sender, 'title') and sender.title:
            return sender.title
        else:
            return str(sender.id) if sender else "Unknown"

class FilteredMessageHandler(MessageHandler):
    """过滤消息处理器 - 支持关键词过滤"""
    
    def __init__(self, keywords: List[str] = None, exclude_keywords: List[str] = None):
        self.keywords = keywords or []
        self.exclude_keywords = exclude_keywords or []
        self.logger = logging.getLogger(f"{__name__}.FilteredMessageHandler")
    
    async def handle_message(self, session_name: str, event: events.NewMessage.Event) -> bool:
        try:
            message_text = event.message.text or ""
            
            # 检查排除关键词
            if self.exclude_keywords:
                for keyword in self.exclude_keywords:
                    if keyword.lower() in message_text.lower():
                        return False  # 跳过此消息
            
            # 检查包含关键词
            if self.keywords:
                found_keyword = False
                for keyword in self.keywords:
                    if keyword.lower() in message_text.lower():
                        found_keyword = True
                        break
                
                if not found_keyword:
                    return False  # 跳过此消息
            
            # 如果通过过滤，记录消息
            sender = await event.get_sender()
            sender_name = sender.username if sender.username else (sender.first_name or str(sender.id))
            
            print(f"🎯 [过滤消息] [{session_name}] [{sender_name}]: {message_text}")
            self.logger.info(f"过滤消息 - Session: {session_name}, 发送者: {sender_name}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"过滤消息时发生错误: {str(e)}")
            return False

class MessageListener:
    """消息监听器 - 管理消息事件监听和处理"""
    
    def __init__(self):
        self.clients: Dict[str, TelegramClient] = {}
        self.message_handlers: List[MessageHandler] = []
        self.logger = logging.getLogger(f"{__name__}.MessageListener")
        self.is_listening = False
        
        # 统计信息
        self.message_count = 0
        self.session_message_count: Dict[str, int] = {}
        self.start_time = None
        
        # 回调函数
        self.on_message_received: Optional[Callable] = None
        self.on_listening_started: Optional[Callable] = None
        self.on_listening_stopped: Optional[Callable] = None
    
    def add_message_handler(self, handler: MessageHandler):
        """添加消息处理器"""
        self.message_handlers.append(handler)
        self.logger.info(f"添加消息处理器: {handler.__class__.__name__}")
    
    def remove_message_handler(self, handler: MessageHandler):
        """移除消息处理器"""
        if handler in self.message_handlers:
            self.message_handlers.remove(handler)
            self.logger.info(f"移除消息处理器: {handler.__class__.__name__}")
    
    def set_callbacks(self,
                     on_message_received: Optional[Callable] = None,
                     on_listening_started: Optional[Callable] = None,
                     on_listening_stopped: Optional[Callable] = None):
        """设置回调函数"""
        self.on_message_received = on_message_received
        self.on_listening_started = on_listening_started
        self.on_listening_stopped = on_listening_stopped
    
    async def setup_client_listeners(self, clients: Dict[str, TelegramClient]):
        """为客户端设置消息监听器"""
        self.clients = clients
        
        for session_name, client in clients.items():
            # 为每个客户端添加消息事件处理器
            @client.on(events.NewMessage)
            async def handle_new_message(event, session=session_name):
                await self._process_message(session, event)
            
            # 初始化消息计数
            self.session_message_count[session_name] = 0
            
            self.logger.info(f"为 Session {session_name} 设置消息监听器")
    
    async def _process_message(self, session_name: str, event: events.NewMessage.Event):
        """处理接收到的消息"""
        try:
            # 更新统计信息
            self.message_count += 1
            self.session_message_count[session_name] += 1
            
            # 触发回调
            if self.on_message_received:
                await self.on_message_received(session_name, event)
            
            # 依次调用消息处理器
            for handler in self.message_handlers:
                try:
                    handled = await handler.handle_message(session_name, event)
                    if handled:
                        break  # 如果处理器返回True，停止传递给后续处理器
                except Exception as e:
                    self.logger.error(f"消息处理器 {handler.__class__.__name__} 处理失败: {str(e)}")
            
        except Exception as e:
            self.logger.error(f"处理消息时发生错误: {str(e)}")
    
    async def start_listening(self):
        """开始监听消息"""
        if self.is_listening:
            self.logger.warning("消息监听器已在运行")
            return
        
        if not self.clients:
            self.logger.error("没有可用的客户端进行监听")
            return
        
        self.is_listening = True
        self.start_time = datetime.now()
        self.message_count = 0
        
        self.logger.info(f"开始监听 {len(self.clients)} 个session的消息")
        
        # 触发回调
        if self.on_listening_started:
            await self.on_listening_started()
        
        # 保持监听状态
        try:
            while self.is_listening:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            self.logger.info("消息监听被取消")
        finally:
            await self.stop_listening()
    
    async def stop_listening(self):
        """停止监听消息"""
        if not self.is_listening:
            return
        
        self.is_listening = False
        self.logger.info("停止消息监听")
        
        # 触发回调
        if self.on_listening_stopped:
            await self.on_listening_stopped()
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取监听统计信息"""
        runtime = None
        if self.start_time:
            runtime = datetime.now() - self.start_time
        
        return {
            'is_listening': self.is_listening,
            'total_messages': self.message_count,
            'session_message_count': self.session_message_count.copy(),
            'active_sessions': len(self.clients),
            'message_handlers': len(self.message_handlers),
            'start_time': self.start_time,
            'runtime': runtime
        }
    
    def print_statistics(self):
        """打印统计信息"""
        stats = self.get_statistics()
        
        print("\n📈 消息监听统计:")
        print("-" * 40)
        print(f"监听状态: {'🟢 运行中' if stats['is_listening'] else '🔴 已停止'}")
        print(f"活跃Session: {stats['active_sessions']}")
        print(f"消息处理器: {stats['message_handlers']}")
        print(f"总消息数: {stats['total_messages']}")
        
        if stats['start_time']:
            print(f"开始时间: {stats['start_time'].strftime('%Y-%m-%d %H:%M:%S')}")
        
        if stats['runtime']:
            hours, remainder = divmod(stats['runtime'].total_seconds(), 3600)
            minutes, seconds = divmod(remainder, 60)
            print(f"运行时间: {int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}")
        
        if stats['session_message_count']:
            print("\n各Session消息数:")
            for session, count in stats['session_message_count'].items():
                print(f"  📱 {session}: {count}")
        print()

class MessageRouter:
    """消息路由器 - 根据条件将消息路由到不同的处理器"""
    
    def __init__(self):
        self.routes: List[tuple] = []  # (condition_func, handler)
        self.default_handler: Optional[MessageHandler] = None
        self.logger = logging.getLogger(f"{__name__}.MessageRouter")
    
    def add_route(self, condition_func: Callable, handler: MessageHandler):
        """添加路由规则"""
        self.routes.append((condition_func, handler))
        self.logger.info(f"添加路由规则: {handler.__class__.__name__}")
    
    def set_default_handler(self, handler: MessageHandler):
        """设置默认处理器"""
        self.default_handler = handler
        self.logger.info(f"设置默认处理器: {handler.__class__.__name__}")
    
    async def route_message(self, session_name: str, event: events.NewMessage.Event):
        """路由消息到合适的处理器"""
        try:
            # 检查路由规则
            for condition_func, handler in self.routes:
                if await condition_func(session_name, event):
                    await handler.handle_message(session_name, event)
                    return
            
            # 如果没有匹配的路由，使用默认处理器
            if self.default_handler:
                await self.default_handler.handle_message(session_name, event)
            
        except Exception as e:
            self.logger.error(f"路由消息时发生错误: {str(e)}")

# 预定义的条件函数
async def is_private_message(session_name: str, event: events.NewMessage.Event) -> bool:
    """检查是否为私聊消息"""
    return event.is_private

async def is_group_message(session_name: str, event: events.NewMessage.Event) -> bool:
    """检查是否为群组消息"""
    return event.is_group

async def is_channel_message(session_name: str, event: events.NewMessage.Event) -> bool:
    """检查是否为频道消息"""
    return event.is_channel

def contains_keyword(keyword: str):
    """创建包含关键词的条件函数"""
    async def condition(session_name: str, event: events.NewMessage.Event) -> bool:
        message_text = event.message.text or ""
        return keyword.lower() in message_text.lower()
    return condition

def from_session(target_session: str):
    """创建来自特定session的条件函数"""
    async def condition(session_name: str, event: events.NewMessage.Event) -> bool:
        return session_name == target_session
    return condition

async def main():
    """消息监听主函数"""
    import signal
    import sys
    
    # 导入会话管理器
    from session_manager import get_session_manager
    from env_config import env_config
    
    # 配置日志
    logging.basicConfig(
        level=getattr(logging, env_config.log_level),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('logs/listener_daemon.log'),
            logging.StreamHandler()
        ]
    )
    logger = logging.getLogger(__name__)
    
    print("🎧 Telegram消息监听器")
    print("=" * 50)
    
    # 创建消息监听器
    listener = MessageListener()
    
    # 添加默认消息处理器
    default_handler = DefaultMessageHandler()
    listener.add_message_handler(default_handler)
    
    # 设置信号处理
    def signal_handler(signum, frame):
        logger.info(f"收到信号 {signum}，正在停止...")
        listener.is_listening = False
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # 启动所有会话
        logger.info("正在启动会话...")
        session_manager = get_session_manager()
        active_sessions = await session_manager.start_all_sessions()
        
        if not active_sessions:
            logger.error("没有可用的会话")
            return 1
        
        logger.info(f"成功启动 {len(active_sessions)} 个会话")
        
        # 获取客户端
        clients = {}
        for session_id in active_sessions:
            client = await session_manager.get_client(session_id)
            if client:
                clients[session_id] = client
        
        if not clients:
            logger.error("没有可用的客户端")
            return 1
        
        # 设置消息监听器
        await listener.setup_client_listeners(clients)
        
        print(f"✅ 开始监听 {len(clients)} 个会话的消息")
        print("🛑 按 Ctrl+C 停止监听")
        
        # 开始监听
        await listener.start_listening()
        
    except KeyboardInterrupt:
        logger.info("用户中断程序")
        return 0
    except Exception as e:
        logger.error(f"程序运行失败: {e}")
        return 1
    finally:
        # 断开所有会话
        session_manager = get_session_manager()
        await session_manager.disconnect_all()
        logger.info("所有会话已断开")

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
