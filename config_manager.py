"""
配置管理器 - 统一管理所有配置信息，支持配置文件、环境变量和动态配置
"""

import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Union, List
from dataclasses import dataclass, asdict
from datetime import datetime


class UnifiedEnvResolver:
    """统一环境变量读取入口（优先级：系统环境变量 > .env > 默认值）"""

    def __init__(self, env_file: str = ".env"):
        self.env_file = Path(env_file)
        self._dotenv_values: Dict[str, str] = {}
        self._load_dotenv_once()

    def _load_dotenv_once(self):
        if not self.env_file.exists():
            return
        try:
            with open(self.env_file, "r", encoding="utf-8") as f:
                for raw_line in f:
                    line = raw_line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, value = line.split("=", 1)
                        self._dotenv_values[key.strip()] = value.strip().strip('"').strip("'")
        except Exception:
            # 统一入口不应因 .env 读取失败中断运行
            pass

    def get(self, *keys: str, default: Any = None) -> Any:
        for key in keys:
            if key in os.environ:
                return os.environ[key]
            if key in self._dotenv_values:
                return self._dotenv_values[key]
        return default


_env_resolver: Optional[UnifiedEnvResolver] = None


def get_env_resolver() -> UnifiedEnvResolver:
    global _env_resolver
    if _env_resolver is None:
        _env_resolver = UnifiedEnvResolver()
    return _env_resolver

@dataclass
class TelegramConfig:
    """Telegram API配置"""
    api_id: int
    api_hash: str
    sessions_dir: str = 'sessions'

@dataclass
class LoggingConfig:
    """日志配置"""
    level: str = 'INFO'
    file: str = 'telegram_multi_session.log'
    format: str = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    backup_count: int = 5

@dataclass
class ConnectionConfig:
    """连接配置"""
    retries: int = 3
    timeout: int = 30
    reconnect_delay: int = 5
    max_reconnect_attempts: int = 5
    connection_check_interval: int = 30

@dataclass
class MessageConfig:
    """消息处理配置"""
    format: str = "[{session}] [{time}] [{sender}]: {message}"
    time_format: str = '%Y-%m-%d %H:%M:%S'
    max_message_length: int = 1000
    enable_message_logging: bool = True

@dataclass
class FilterConfig:
    """消息过滤配置"""
    keywords: list = None
    exclude_keywords: list = None
    enable_private_messages: bool = True
    enable_group_messages: bool = True
    enable_channel_messages: bool = True

@dataclass
class KeywordConfig:
    """关键词监听配置"""
    enabled: bool = False
    keywords: list = None
    output_file: str = "keyword.txt"
    only_groups: bool = True  # 只监听群组消息
    avoid_duplicates: bool = True  # 避免重复记录用户

@dataclass
class AppConfig:
    """应用程序总配置"""
    telegram: TelegramConfig
    logging: LoggingConfig
    connection: ConnectionConfig
    message: MessageConfig
    filter: FilterConfig
    keyword: KeywordConfig
    
    def __post_init__(self):
        # 确保列表字段不为None
        if self.filter.keywords is None:
            self.filter.keywords = []
        if self.filter.exclude_keywords is None:
            self.filter.exclude_keywords = []
        if self.keyword.keywords is None:
            self.keyword.keywords = ["重要", "紧急", "urgent", "important"]

class ConfigManager:
    """配置管理器"""
    
    def __init__(self, config_file: str = 'message_config.json'):
        self.config_file = Path(config_file)
        self.config: Optional[AppConfig] = None
        self.logger = logging.getLogger(f"{__name__}.ConfigManager")
        
        # 默认配置
        self._default_config = self._create_default_config()
    
    def _create_default_config(self) -> AppConfig:
        """创建默认配置"""
        return AppConfig(
            telegram=TelegramConfig(
                api_id=0,  # 需要用户设置
                api_hash="",  # 需要用户设置
                sessions_dir="sessions"
            ),
            logging=LoggingConfig(),
            connection=ConnectionConfig(),
            message=MessageConfig(),
            filter=FilterConfig(),
            keyword=KeywordConfig()
        )
    
    def load_config(self) -> AppConfig:
        """加载配置"""
        try:
            # 首先尝试从文件加载
            if self.config_file.exists():
                self.config = self._load_from_file()
                self.logger.info(f"从文件加载配置: {self.config_file}")
            else:
                self.config = self._default_config
                self.logger.info("使用默认配置")
            
            # 从环境变量覆盖配置
            self._load_from_env()
            
            # 验证配置
            self._validate_config()
            
            return self.config
            
        except Exception as e:
            self.logger.error(f"加载配置失败: {str(e)}")
            self.config = self._default_config
            return self.config
    
    def _load_from_file(self) -> AppConfig:
        """从文件加载配置"""
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            return AppConfig(
                telegram=TelegramConfig(**data.get('telegram', {})),
                logging=LoggingConfig(**data.get('logging', {})),
                connection=ConnectionConfig(**data.get('connection', {})),
                message=MessageConfig(**data.get('message', {})),
                filter=FilterConfig(**data.get('filter', {})),
                keyword=KeywordConfig(**data.get('keyword', {}))
            )
            
        except Exception as e:
            self.logger.error(f"从文件加载配置失败: {str(e)}")
            raise
    
    def _load_from_env(self):
        """从环境变量加载配置"""
        if not self.config:
            return

        env = get_env_resolver()
        
        # Telegram配置
        api_id = env.get('TELEGRAM_API_ID', 'API_ID')
        if api_id:
            self.config.telegram.api_id = int(api_id)
        api_hash = env.get('TELEGRAM_API_HASH', 'API_HASH')
        if api_hash:
            self.config.telegram.api_hash = api_hash
        sessions_dir = env.get('SESSIONS_DIR', 'SESSION_DIRECTORY')
        if sessions_dir:
            self.config.telegram.sessions_dir = sessions_dir
        
        # 日志配置
        log_level = env.get('LOG_LEVEL')
        if log_level:
            self.config.logging.level = log_level
        log_file = env.get('LOG_FILE')
        if log_file:
            self.config.logging.file = log_file
        
        # 连接配置
        retries = env.get('CONNECTION_RETRIES', 'RETRY_ATTEMPTS')
        if retries:
            self.config.connection.retries = int(retries)
        timeout = env.get('CONNECTION_TIMEOUT')
        if timeout:
            self.config.connection.timeout = int(timeout)
        reconnect_delay = env.get('RECONNECT_DELAY', 'RETRY_DELAY')
        if reconnect_delay:
            self.config.connection.reconnect_delay = int(reconnect_delay)
        
        self.logger.info("已从环境变量更新配置")
    
    def _load_dotenv(self):
        """手动加载.env文件"""
        env_file = Path('.env')
        if env_file.exists():
            try:
                with open(env_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith('#') and '=' in line:
                            key, value = line.split('=', 1)
                            key = key.strip()
                            value = value.strip().strip('"').strip("'")
                            os.environ[key] = value
                self.logger.info("已加载.env文件")
            except Exception as e:
                self.logger.warning(f"加载.env文件失败: {str(e)}")
    
    def _validate_config(self):
        """验证配置"""
        if not self.config:
            raise ValueError("配置未加载")
        
        # 验证必需的配置
        if self.config.telegram.api_id == 0:
            raise ValueError("Telegram API ID 未设置")
        if not self.config.telegram.api_hash:
            raise ValueError("Telegram API Hash 未设置")
        
        # 验证sessions目录
        sessions_path = Path(self.config.telegram.sessions_dir)
        if not sessions_path.exists():
            self.logger.warning(f"Sessions目录不存在，将创建: {sessions_path}")
            sessions_path.mkdir(parents=True, exist_ok=True)
        
        self.logger.info("配置验证通过")
    
    def save_config(self, config: Optional[AppConfig] = None):
        """保存配置到文件"""
        if config:
            self.config = config
        
        if not self.config:
            raise ValueError("没有配置可保存")
        
        try:
            # 转换为字典
            config_dict = {
                'telegram': asdict(self.config.telegram),
                'logging': asdict(self.config.logging),
                'connection': asdict(self.config.connection),
                'message': asdict(self.config.message),
                'filter': asdict(self.config.filter)
            }
            
            # 保存到文件
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config_dict, f, indent=2, ensure_ascii=False)
            
            self.logger.info(f"配置已保存到: {self.config_file}")
            
        except Exception as e:
            self.logger.error(f"保存配置失败: {str(e)}")
            raise
    
    def get_config(self) -> AppConfig:
        """获取当前配置"""
        if not self.config:
            return self.load_config()
        return self.config
    
    def update_config(self, **kwargs):
        """更新配置"""
        if not self.config:
            self.load_config()
        
        # 更新配置字段
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
                self.logger.info(f"更新配置: {key} = {value}")
        
        # 自动保存
        self.save_config()
    
    def create_sample_config(self):
        """创建示例配置文件"""
        sample_config = AppConfig(
            telegram=TelegramConfig(
                api_id=0,  # 将从.env文件的TELEGRAM_API_ID读取
                api_hash="",  # 将从.env文件的TELEGRAM_API_HASH读取
                sessions_dir="sessions"  # 将从.env文件的SESSIONS_DIR读取
            ),
            logging=LoggingConfig(
                level="INFO",  # 将从.env文件的LOG_LEVEL读取
                file="message_listener.log"  # 将从.env文件的LOG_FILE读取
            ),
            connection=ConnectionConfig(
                retries=3,  # 将从.env文件的CONNECTION_RETRIES读取
                timeout=30,  # 将从.env文件的CONNECTION_TIMEOUT读取
                reconnect_delay=5  # 将从.env文件的RECONNECT_DELAY读取
            ),
            message=MessageConfig(
                format="[{session}] [{time}] [{sender}]: {message}",
                time_format="%Y-%m-%d %H:%M:%S"
            ),
            filter=FilterConfig(
                keywords=["重要", "urgent"],
                exclude_keywords=["广告", "spam"],
                enable_private_messages=True,
                enable_group_messages=True,
                enable_channel_messages=True
            ),
            keyword=KeywordConfig(
                enabled=False,  # 默认禁用，用户可手动启用
                keywords=["重要", "紧急", "urgent", "important"],
                output_file="keyword.txt",
                only_groups=True,
                avoid_duplicates=True
            )
        )
        
        sample_file = self.config_file.with_name('message_config.json')
        
        try:
            config_dict = {
                'telegram': asdict(sample_config.telegram),
                'logging': asdict(sample_config.logging),
                'connection': asdict(sample_config.connection),
                'message': asdict(sample_config.message),
                'filter': asdict(sample_config.filter),
                'keyword': asdict(sample_config.keyword)
            }
            
            with open(sample_file, 'w', encoding='utf-8') as f:
                json.dump(config_dict, f, indent=2, ensure_ascii=False)
            
            print(f"✅ 示例配置文件已创建: {sample_file}")
            print("📋 重要提示:")
            print("  1. 请先创建 .env 文件（参考 env.example）")
            print("  2. 在 .env 文件中设置 API 信息和系统配置")
            print("  3. message_config.json 中的 telegram、logging、connection 配置将从 .env 文件读取")
            print("  4. 只需在 message_config.json 中配置 message 和 filter 相关参数")
            
        except Exception as e:
            self.logger.error(f"创建示例配置失败: {str(e)}")
            raise
    
    def print_config(self):
        """打印当前配置"""
        if not self.config:
            self.load_config()
        
        print("\n📋 当前配置:")
        print("-" * 50)
        
        print("🔑 Telegram配置:")
        print(f"  API ID: {self.config.telegram.api_id}")
        print(f"  API Hash: {'*' * len(self.config.telegram.api_hash) if self.config.telegram.api_hash else '未设置'}")
        print(f"  Sessions目录: {self.config.telegram.sessions_dir}")
        
        print("\n📝 日志配置:")
        print(f"  级别: {self.config.logging.level}")
        print(f"  文件: {self.config.logging.file}")
        print(f"  最大文件大小: {self.config.logging.max_file_size // 1024 // 1024}MB")
        
        print("\n🔌 连接配置:")
        print(f"  重试次数: {self.config.connection.retries}")
        print(f"  超时时间: {self.config.connection.timeout}秒")
        print(f"  重连延迟: {self.config.connection.reconnect_delay}秒")
        print(f"  检查间隔: {self.config.connection.connection_check_interval}秒")
        
        print("\n💬 消息配置:")
        print(f"  格式: {self.config.message.format}")
        print(f"  时间格式: {self.config.message.time_format}")
        print(f"  最大长度: {self.config.message.max_message_length}")
        
        print("\n🔍 过滤配置:")
        print(f"  关键词: {self.config.filter.keywords}")
        print(f"  排除关键词: {self.config.filter.exclude_keywords}")
        print(f"  私聊消息: {'✅' if self.config.filter.enable_private_messages else '❌'}")
        print(f"  群组消息: {'✅' if self.config.filter.enable_group_messages else '❌'}")
        print(f"  频道消息: {'✅' if self.config.filter.enable_channel_messages else '❌'}")
        print()

class ConfigValidator:
    """配置验证器"""
    
    @staticmethod
    def validate_telegram_config(config: TelegramConfig) -> List[str]:
        """验证Telegram配置"""
        errors = []
        
        if config.api_id <= 0:
            errors.append("API ID 必须大于0")
        
        if not config.api_hash or len(config.api_hash) < 10:
            errors.append("API Hash 无效")
        
        if not config.sessions_dir:
            errors.append("Sessions目录不能为空")
        
        return errors
    
    @staticmethod
    def validate_logging_config(config: LoggingConfig) -> List[str]:
        """验证日志配置"""
        errors = []
        
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if config.level not in valid_levels:
            errors.append(f"日志级别必须是: {', '.join(valid_levels)}")
        
        if config.max_file_size <= 0:
            errors.append("最大文件大小必须大于0")
        
        if config.backup_count < 0:
            errors.append("备份文件数量不能小于0")
        
        return errors
    
    @staticmethod
    def validate_connection_config(config: ConnectionConfig) -> List[str]:
        """验证连接配置"""
        errors = []
        
        if config.retries < 0:
            errors.append("重试次数不能小于0")
        
        if config.timeout <= 0:
            errors.append("超时时间必须大于0")
        
        if config.reconnect_delay < 0:
            errors.append("重连延迟不能小于0")
        
        return errors
    
    @staticmethod
    def validate_full_config(config: AppConfig) -> List[str]:
        """验证完整配置"""
        errors = []
        
        errors.extend(ConfigValidator.validate_telegram_config(config.telegram))
        errors.extend(ConfigValidator.validate_logging_config(config.logging))
        errors.extend(ConfigValidator.validate_connection_config(config.connection))
        
        return errors

# 全局配置管理器实例
_config_manager = None

def get_config_manager(config_file: str = 'message_config.json') -> ConfigManager:
    """获取全局配置管理器实例"""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager(config_file)
    return _config_manager

def get_config() -> AppConfig:
    """获取当前配置"""
    return get_config_manager().get_config()
