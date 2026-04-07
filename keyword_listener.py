"""
关键词监听器 - 监听群组中的关键词并记录发送者用户名
"""

import logging
import asyncio
from datetime import datetime
from pathlib import Path
from typing import List, Set, Optional
from telethon import events
from telethon.tl.types import Message, User, Chat, Channel

class KeywordListener:
    """关键词监听器 - 监听指定关键词并记录用户名"""
    
    def __init__(self, keywords: List[str], output_file: str = "keyword.txt"):
        self.keywords = [kw.lower() for kw in keywords]  # 转换为小写便于匹配
        self.output_file = Path(output_file)
        self.logger = logging.getLogger(f"{__name__}.KeywordListener")
        self.recorded_users: Set[str] = set()  # 避免重复记录
        
        # 确保输出文件存在
        self.output_file.touch(exist_ok=True)
        
        # 加载已记录的用户名
        self._load_recorded_users()
        
        self.logger.info(f"关键词监听器已初始化，监听关键词: {keywords}")
        self.logger.info(f"输出文件: {self.output_file}")
    
    def _load_recorded_users(self):
        """加载已记录的用户名"""
        try:
            if self.output_file.exists():
                with open(self.output_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        username = line.strip()
                        if username:
                            self.recorded_users.add(username)
                self.logger.info(f"已加载 {len(self.recorded_users)} 个已记录用户名")
        except Exception as e:
            self.logger.error(f"加载已记录用户名失败: {str(e)}")
    
    def add_keyword(self, keyword: str):
        """添加新的关键词"""
        keyword_lower = keyword.lower()
        if keyword_lower not in self.keywords:
            self.keywords.append(keyword_lower)
            self.logger.info(f"添加新关键词: {keyword}")
    
    def remove_keyword(self, keyword: str):
        """移除关键词"""
        keyword_lower = keyword.lower()
        if keyword_lower in self.keywords:
            self.keywords.remove(keyword_lower)
            self.logger.info(f"移除关键词: {keyword}")
    
    def get_keywords(self) -> List[str]:
        """获取当前监听的关键词列表"""
        return self.keywords.copy()
    
    async def handle_message(self, session_name: str, event: events.NewMessage.Event) -> bool:
        """处理消息事件"""
        try:
            message = event.message
            if not message or not message.text:
                return False
            
            # 检查是否为群组消息
            if not (hasattr(event.chat, 'megagroup') and event.chat.megagroup) and \
               not (hasattr(event.chat, 'broadcast') and not event.chat.broadcast):
                return False  # 只处理群组消息
            
            message_text = message.text.lower()
            
            # 检查是否包含关键词
            found_keywords = []
            for keyword in self.keywords:
                if keyword in message_text:
                    found_keywords.append(keyword)
            
            if not found_keywords:
                return False
            
            # 获取发送者信息
            sender = await event.get_sender()
            if not sender:
                return False
            
            # 获取用户名
            username = None
            if hasattr(sender, 'username') and sender.username:
                username = sender.username
            elif hasattr(sender, 'first_name') and sender.first_name:
                username = sender.first_name
                if hasattr(sender, 'last_name') and sender.last_name:
                    username += f" {sender.last_name}"
            else:
                username = f"User_{sender.id}"
            
            # 检查是否已记录过此用户
            if username in self.recorded_users:
                self.logger.debug(f"用户 {username} 已记录过，跳过")
                return True
            
            # 记录用户名到文件
            await self._save_username(username, found_keywords, session_name, event.chat)
            
            return True
            
        except Exception as e:
            self.logger.error(f"处理关键词消息时发生错误: {str(e)}")
            return False
    
    async def _save_username(self, username: str, keywords: List[str], session_name: str, chat):
        """保存用户名到文件"""
        try:
            # 获取群组信息
            chat_title = "Unknown"
            if hasattr(chat, 'title') and chat.title:
                chat_title = chat.title
            elif hasattr(chat, 'username') and chat.username:
                chat_title = chat.username
            
            # 构建记录信息
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            keywords_str = ", ".join(keywords)
            
            # 写入文件
            with open(self.output_file, 'a', encoding='utf-8') as f:
                f.write(f"{username}\n")
            
            # 添加到已记录集合
            self.recorded_users.add(username)
            
            # 记录详细日志
            self.logger.info(f"记录关键词用户: {username}")
            self.logger.info(f"  时间: {timestamp}")
            self.logger.info(f"  关键词: {keywords_str}")
            self.logger.info(f"  群组: {chat_title}")
            self.logger.info(f"  Session: {session_name}")
            
            # 控制台输出
            print(f"🔍 发现关键词用户: {username}")
            print(f"   关键词: {keywords_str}")
            print(f"   群组: {chat_title}")
            print(f"   时间: {timestamp}")
            print()
            
        except Exception as e:
            self.logger.error(f"保存用户名失败: {str(e)}")
    
    def get_recorded_count(self) -> int:
        """获取已记录的用户数量"""
        return len(self.recorded_users)
    
    def clear_recorded_users(self):
        """清空已记录的用户名（仅内存，不删除文件）"""
        self.recorded_users.clear()
        self.logger.info("已清空内存中的用户记录")
    
    def print_statistics(self):
        """打印统计信息"""
        print(f"\n📊 关键词监听统计:")
        print(f"  监听关键词: {', '.join(self.keywords)}")
        print(f"  已记录用户: {len(self.recorded_users)} 个")
        print(f"  输出文件: {self.output_file}")
        print()

class KeywordConfig:
    """关键词监听配置"""
    
    def __init__(self, keywords: List[str] = None, output_file: str = "keyword.txt", 
                 enabled: bool = True):
        self.keywords = keywords or ["重要", "紧急", "urgent", "important"]
        self.output_file = output_file
        self.enabled = enabled
    
    @classmethod
    def from_dict(cls, data: dict):
        """从字典创建配置"""
        return cls(
            keywords=data.get('keywords', ["重要", "紧急", "urgent", "important"]),
            output_file=data.get('output_file', "keyword.txt"),
            enabled=data.get('enabled', True)
        )
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'keywords': self.keywords,
            'output_file': self.output_file,
            'enabled': self.enabled
        }

class KeywordMessageHandler:
    """关键词消息处理器 - 集成到现有的消息监听系统"""
    
    def __init__(self, config: KeywordConfig):
        self.config = config
        self.listener = None
        self.logger = logging.getLogger(f"{__name__}.KeywordMessageHandler")
        
        if config.enabled:
            self.listener = KeywordListener(config.keywords, config.output_file)
            self.logger.info("关键词消息处理器已启用")
        else:
            self.logger.info("关键词消息处理器已禁用")
    
    async def handle_message(self, session_name: str, event: events.NewMessage.Event) -> bool:
        """处理消息 - 兼容现有的MessageHandler接口"""
        if not self.config.enabled or not self.listener:
            return False
        
        return await self.listener.handle_message(session_name, event)
    
    def get_statistics(self) -> dict:
        """获取统计信息"""
        if not self.listener:
            return {"enabled": False}
        
        return {
            "enabled": True,
            "keywords": self.listener.get_keywords(),
            "recorded_count": self.listener.get_recorded_count(),
            "output_file": str(self.listener.output_file)
        }
    
    def print_statistics(self):
        """打印统计信息"""
        if self.listener:
            self.listener.print_statistics()
        else:
            print("📊 关键词监听: 已禁用")
