"""
邀请配置加载器 - 加载和管理邀请任务配置
"""

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from env_config import env_config

@dataclass
class InviteCampaign:
    """邀请活动配置"""
    name: str
    target_group: str
    total_invite_count: int
    invite_per_session: int = 50
    batch_size: int = 5
    min_delay: float = 30.0
    max_delay: float = 60.0
    enabled: bool = True
    description: str = ""

@dataclass
class InviteSettings:
    """邀请设置"""
    retry_attempts: int = 3
    flood_wait_multiplier: float = 1.2
    auto_join_target_group: bool = True
    skip_bots: bool = True
    skip_premium_users: bool = False
    max_errors_per_session: int = 10
    # 新增：自动将拉人的session升为管理员
    auto_promote_inviter_session: bool = False
    admin_session_name: str = ""
    admin_rank: str = "管理员"
    # 新增：会话间邀请间隔（秒）
    inter_session_delay_min: float = 3.0
    inter_session_delay_max: float = 7.0
    # 新增：邀请限速（账号/IP/全局）
    rate_limit: Dict[str, Any] = None

    def __post_init__(self):
        if self.rate_limit is None:
            self.rate_limit = {
                "enabled": True,
                "window_seconds": 3600,
                "max_per_session": 20,
                "max_per_ip": 50,
                "max_global": 300
            }

@dataclass
class UserFilters:
    """用户过滤设置"""
    min_user_id: int = 1000
    max_user_id: int = 999999999999
    exclude_patterns: List[str] = None
    include_verified_only: bool = False
    exclude_deleted_accounts: bool = True
    
    def __post_init__(self):
        if self.exclude_patterns is None:
            self.exclude_patterns = ["bot", "spam", "fake"]

@dataclass
class SafetyLimits:
    """安全限制设置"""
    max_invites_per_hour: int = 200
    max_invites_per_day: int = 1000
    cooldown_after_flood: int = 3600
    stop_on_peer_flood: bool = True

class InviteConfigLoader:
    """邀请配置加载器（优先级：env > config.json > default）"""
    
    def __init__(self, config_file: Optional[str] = None):
        self.env_config = env_config
        self.config_file = Path(config_file or self.env_config.invite_config_file)
        self.logger = logging.getLogger(f"{__name__}.InviteConfigLoader")
        
        self.campaigns: List[InviteCampaign] = []
        self.settings: InviteSettings = InviteSettings()
        self.user_filters: UserFilters = UserFilters()
        self.safety_limits: SafetyLimits = SafetyLimits()
        self._raw_config_data: Dict[str, Any] = {}
        self._resolved_config_data: Dict[str, Any] = {}
    
    def load_config(self) -> bool:
        """加载配置文件"""
        try:
            config_data = self.get_resolved_config_data()
            self._raw_config_data = config_data
            
            # 加载邀请活动
            self._load_campaigns(config_data.get('invite_campaigns', []))
            
            # 加载邀请设置
            self._load_settings(config_data.get('invite_settings', {}))
            
            # 加载用户过滤
            self._load_user_filters(config_data.get('user_filters', {}))
            
            # 加载安全限制
            self._load_safety_limits(config_data.get('safety_limits', {}))

            # 启动阶段做一次前置 schema 校验，不通过即失败
            validation_errors = self.validate_config()
            if validation_errors:
                for err in validation_errors:
                    self.logger.error(f"配置校验失败: {err}")
                return False
            
            self.logger.info(f"成功加载配置文件: {self.config_file}")
            return True
            
        except Exception as e:
            self.logger.error(f"加载配置文件失败: {str(e)}")
            return False

    def get_resolved_config_data(self) -> Dict[str, Any]:
        """
        获取最终生效配置（env > config.json > default）。
        仅合并邀请主流程相关键，避免影响其他模块行为。
        """
        base_config = self._build_default_config_dict()
        file_config = self._load_file_config_dict()
        merged = self._deep_merge(base_config, file_config)
        self._apply_env_overrides(merged)
        self._resolved_config_data = merged
        return merged

    def _build_default_config_dict(self) -> Dict[str, Any]:
        default_settings = InviteSettings()
        default_filters = UserFilters()
        default_limits = SafetyLimits()
        return {
            "invite_campaigns": [],
            "invite_settings": {
                "retry_attempts": default_settings.retry_attempts,
                "flood_wait_multiplier": default_settings.flood_wait_multiplier,
                "auto_join_target_group": default_settings.auto_join_target_group,
                "skip_bots": default_settings.skip_bots,
                "skip_premium_users": default_settings.skip_premium_users,
                "max_errors_per_session": default_settings.max_errors_per_session,
                "auto_promote_inviter_session": default_settings.auto_promote_inviter_session,
                "admin_session_name": default_settings.admin_session_name,
                "admin_rank": default_settings.admin_rank,
                "inter_session_delay_min": default_settings.inter_session_delay_min,
                "inter_session_delay_max": default_settings.inter_session_delay_max,
                "rate_limit": dict(default_settings.rate_limit or {}),
            },
            "user_filters": {
                "min_user_id": default_filters.min_user_id,
                "max_user_id": default_filters.max_user_id,
                "exclude_patterns": list(default_filters.exclude_patterns or []),
                "include_verified_only": default_filters.include_verified_only,
                "exclude_deleted_accounts": default_filters.exclude_deleted_accounts,
            },
            "safety_limits": {
                "max_invites_per_hour": default_limits.max_invites_per_hour,
                "max_invites_per_day": default_limits.max_invites_per_day,
                "cooldown_after_flood": default_limits.cooldown_after_flood,
                "stop_on_peer_flood": default_limits.stop_on_peer_flood,
            },
        }

    def _load_file_config_dict(self) -> Dict[str, Any]:
        if not self.config_file.exists():
            self.logger.warning(f"配置文件不存在: {self.config_file}")
            self._create_default_config()
            return {}
        with open(self.config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(base)
        for key, value in (override or {}).items():
            if isinstance(result.get(key), dict) and isinstance(value, dict):
                result[key] = InviteConfigLoader._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    @staticmethod
    def _get_env_value(*keys: str) -> Optional[str]:
        for key in keys:
            value = os.getenv(key)
            if value is not None and str(value).strip() != "":
                return value
        return None

    @staticmethod
    def _parse_bool(value: str) -> bool:
        return str(value).strip().lower() in ("1", "true", "yes", "on")

    def _apply_env_overrides(self, config_data: Dict[str, Any]) -> None:
        settings = config_data.setdefault("invite_settings", {})
        rate_limit = settings.setdefault("rate_limit", {})

        bool_env_map = {
            "INVITE_RATE_LIMIT_ENABLED": ("invite_settings", "rate_limit", "enabled"),
        }
        int_env_map = {
            "INVITE_RETRY_ATTEMPTS": ("invite_settings", "retry_attempts"),
            "INVITE_MAX_ERRORS_PER_SESSION": ("invite_settings", "max_errors_per_session"),
            "INVITE_RATE_LIMIT_WINDOW_SECONDS": ("invite_settings", "rate_limit", "window_seconds"),
            "INVITE_RATE_LIMIT_MAX_PER_SESSION": ("invite_settings", "rate_limit", "max_per_session"),
            "INVITE_RATE_LIMIT_MAX_PER_IP": ("invite_settings", "rate_limit", "max_per_ip"),
            "INVITE_RATE_LIMIT_MAX_GLOBAL": ("invite_settings", "rate_limit", "max_global"),
        }
        float_env_map = {
            "INVITE_FLOOD_WAIT_MULTIPLIER": ("invite_settings", "flood_wait_multiplier"),
            "INVITE_INTER_SESSION_DELAY_MIN": ("invite_settings", "inter_session_delay_min"),
            "INVITE_INTER_SESSION_DELAY_MAX": ("invite_settings", "inter_session_delay_max"),
        }

        for env_key, path in bool_env_map.items():
            raw = self._get_env_value(env_key)
            if raw is None:
                continue
            self._set_nested(config_data, path, self._parse_bool(raw))

        for env_key, path in int_env_map.items():
            raw = self._get_env_value(env_key)
            if raw is None:
                continue
            try:
                self._set_nested(config_data, path, int(raw))
            except ValueError:
                self.logger.warning(f"忽略无效整数环境变量 {env_key}={raw}")

        for env_key, path in float_env_map.items():
            raw = self._get_env_value(env_key)
            if raw is None:
                continue
            try:
                self._set_nested(config_data, path, float(raw))
            except ValueError:
                self.logger.warning(f"忽略无效浮点环境变量 {env_key}={raw}")

    @staticmethod
    def _set_nested(data: Dict[str, Any], path: tuple, value: Any) -> None:
        node = data
        for key in path[:-1]:
            node = node.setdefault(key, {})
        node[path[-1]] = value
    
    def _load_campaigns(self, campaigns_data: List[Dict]):
        """加载邀请活动配置"""
        self.campaigns = []
        for campaign_data in campaigns_data:
            try:
                campaign = InviteCampaign(**campaign_data)
                self.campaigns.append(campaign)
            except Exception as e:
                self.logger.error(f"加载邀请活动配置失败: {str(e)}")
    
    def _load_settings(self, settings_data: Dict):
        """加载邀请设置"""
        try:
            self.settings = InviteSettings(**settings_data)
        except Exception as e:
            self.logger.error(f"加载邀请设置失败: {str(e)}")
            self.settings = InviteSettings()
    
    def _load_user_filters(self, filters_data: Dict):
        """加载用户过滤设置"""
        try:
            self.user_filters = UserFilters(**filters_data)
        except Exception as e:
            self.logger.error(f"加载用户过滤设置失败: {str(e)}")
            self.user_filters = UserFilters()
    
    def _load_safety_limits(self, limits_data: Dict):
        """加载安全限制设置"""
        try:
            self.safety_limits = SafetyLimits(**limits_data)
        except Exception as e:
            self.logger.error(f"加载安全限制设置失败: {str(e)}")
            self.safety_limits = SafetyLimits()
    
    def _create_default_config(self):
        """创建默认配置文件"""
        default_config = {
            "invite_campaigns": [
                {
                    "name": "示例群组邀请",
                    "target_group": "https://t.me/your_target_group",
                    "total_invite_count": 100,
                    "invite_per_session": 50,
                    "batch_size": 5,
                    "min_delay": 30.0,
                    "max_delay": 60.0,
                    "enabled": False,
                    "description": "请修改为你的目标群组"
                }
            ],
            "invite_settings": {
                "retry_attempts": 3,
                "flood_wait_multiplier": 1.2,
                "auto_join_target_group": True,
                "skip_bots": True,
                "skip_premium_users": False,
                "max_errors_per_session": 10,
                "auto_promote_inviter_session": False,
                "admin_session_name": "",
                "admin_rank": "管理员",
                "inter_session_delay_min": 3,
                "inter_session_delay_max": 7,
                "rate_limit": {
                    "enabled": True,
                    "window_seconds": 3600,
                    "max_per_session": 20,
                    "max_per_ip": 50,
                    "max_global": 300
                }
            },
            "user_filters": {
                "min_user_id": 1000,
                "max_user_id": 999999999999,
                "exclude_patterns": ["bot", "spam", "fake"],
                "include_verified_only": False,
                "exclude_deleted_accounts": True
            },
            "safety_limits": {
                "max_invites_per_hour": 200,
                "max_invites_per_day": 1000,
                "cooldown_after_flood": 3600,
                "stop_on_peer_flood": True
            }
        }
        
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(default_config, f, indent=2, ensure_ascii=False)
            self.logger.info(f"已创建默认配置文件: {self.config_file}")
        except Exception as e:
            self.logger.error(f"创建默认配置文件失败: {str(e)}")
    
    def get_enabled_campaigns(self) -> List[InviteCampaign]:
        """获取启用的邀请活动"""
        return [campaign for campaign in self.campaigns if campaign.enabled]
    
    def get_campaign_by_name(self, name: str) -> Optional[InviteCampaign]:
        """根据名称获取邀请活动"""
        for campaign in self.campaigns:
            if campaign.name == name:
                return campaign
        return None
    
    def get_admin_session_name(self) -> str:
        """获取管理员session名称"""
        return getattr(self.settings, 'admin_session_name', 'admin_session_name')
    
    def validate_config(self) -> List[str]:
        """验证配置"""
        errors = []
        
        # 验证环境配置
        env_errors = self.env_config.validate_config()
        errors.extend(env_errors)
        
        # 验证邀请活动
        if not self.campaigns:
            errors.append("没有配置任何邀请活动")
        
        enabled_campaigns = self.get_enabled_campaigns()
        if not enabled_campaigns:
            errors.append("没有启用的邀请活动")
        
        for campaign in enabled_campaigns:
            if not campaign.target_group:
                errors.append(f"邀请活动 '{campaign.name}' 缺少目标群组")
            
            if campaign.total_invite_count <= 0:
                errors.append(f"邀请活动 '{campaign.name}' 邀请数量必须大于0")
            
            if campaign.invite_per_session <= 0:
                errors.append(f"邀请活动 '{campaign.name}' 每Session邀请数量必须大于0")
            if campaign.batch_size <= 0:
                errors.append(f"邀请活动 '{campaign.name}' batch_size 必须大于0")
            if campaign.min_delay < 0 or campaign.max_delay < 0:
                errors.append(f"邀请活动 '{campaign.name}' 延迟必须是非负数")
            if campaign.max_delay < campaign.min_delay:
                errors.append(f"邀请活动 '{campaign.name}' max_delay 不能小于 min_delay")

        # schema: 顶层结构与关键字段类型
        if self._raw_config_data and not isinstance(self._raw_config_data, dict):
            errors.append("config.json 根节点必须是对象")
        campaigns_data = self._raw_config_data.get('invite_campaigns') if isinstance(self._raw_config_data, dict) else None
        if campaigns_data is not None and not isinstance(campaigns_data, list):
            errors.append("invite_campaigns 必须是数组")

        # 邀请设置范围校验
        if self.settings.retry_attempts < 0:
            errors.append("invite_settings.retry_attempts 必须 >= 0")
        if self.settings.flood_wait_multiplier <= 0:
            errors.append("invite_settings.flood_wait_multiplier 必须 > 0")
        if self.settings.max_errors_per_session <= 0:
            errors.append("invite_settings.max_errors_per_session 必须 > 0")
        if self.settings.inter_session_delay_min < 0 or self.settings.inter_session_delay_max < 0:
            errors.append("invite_settings 会话间延迟必须是非负数")
        if self.settings.inter_session_delay_max < self.settings.inter_session_delay_min:
            errors.append("invite_settings.inter_session_delay_max 不能小于 inter_session_delay_min")

        # 安全阈值范围校验
        if self.safety_limits.max_invites_per_hour <= 0:
            errors.append("safety_limits.max_invites_per_hour 必须 > 0")
        if self.safety_limits.max_invites_per_day <= 0:
            errors.append("safety_limits.max_invites_per_day 必须 > 0")
        if self.safety_limits.max_invites_per_day < self.safety_limits.max_invites_per_hour:
            errors.append("safety_limits.max_invites_per_day 不能小于 max_invites_per_hour")
        if self.safety_limits.cooldown_after_flood < 0:
            errors.append("safety_limits.cooldown_after_flood 必须 >= 0")
        
        # 验证文件
        usernames_file = Path(getattr(self.env_config, 'usernames_file', 'usernames.txt'))
        if not usernames_file.exists():
            errors.append(f"用户名文件不存在: {usernames_file}")
        
        return errors
    
    def print_config(self):
        """打印配置信息"""
        print("\n📋 邀请配置信息:")
        print("=" * 50)
        
        # 环境配置
        self.env_config.print_config()
        
        # 邀请活动
        print(f"\n🎯 邀请活动 ({len(self.campaigns)} 个):")
        print("-" * 40)
        for i, campaign in enumerate(self.campaigns, 1):
            status = "✅ 启用" if campaign.enabled else "❌ 禁用"
            print(f"{i}. {campaign.name} ({status})")
            print(f"   群组: {campaign.target_group}")
            print(f"   邀请数: {campaign.total_invite_count}")
            print(f"   每Session: {campaign.invite_per_session}")
            print(f"   批次大小: {campaign.batch_size}")
            print(f"   延迟: {campaign.min_delay}-{campaign.max_delay}秒")
            if campaign.description:
                print(f"   描述: {campaign.description}")
            print()
        
        # 邀请设置
        print("⚙️  邀请设置:")
        print("-" * 40)
        print(f"重试次数: {self.settings.retry_attempts}")
        print(f"洪水等待倍数: {self.settings.flood_wait_multiplier}")
        print(f"自动加入群组: {'是' if self.settings.auto_join_target_group else '否'}")
        print(f"跳过机器人: {'是' if self.settings.skip_bots else '否'}")
        print(f"跳过高级用户: {'是' if self.settings.skip_premium_users else '否'}")
        print(f"每Session最大错误: {self.settings.max_errors_per_session}")
        
        # 安全限制
        print(f"\n🛡️  安全限制:")
        print("-" * 40)
        print(f"每小时最大邀请: {self.safety_limits.max_invites_per_hour}")
        print(f"每天最大邀请: {self.safety_limits.max_invites_per_day}")
        print(f"洪水后冷却: {self.safety_limits.cooldown_after_flood}秒")
        print(f"遇到PeerFlood停止: {'是' if self.safety_limits.stop_on_peer_flood else '否'}")

# 全局配置加载器实例
_invite_config_loader = None

def get_invite_config_loader(config_file: Optional[str] = None) -> InviteConfigLoader:
    """获取全局邀请配置加载器实例"""
    global _invite_config_loader
    if _invite_config_loader is None:
        _invite_config_loader = InviteConfigLoader(config_file)
    return _invite_config_loader
