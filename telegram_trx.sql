/*
 Navicat Premium Dump SQL

 Source Server         : demo
 Source Server Type    : MySQL
 Source Server Version : 50744 (5.7.44-log)
 Source Host           : 127.0.0.1:33061
 Source Schema         : telegram_trx

 Target Server Type    : MySQL
 Target Server Version : 50744 (5.7.44-log)
 File Encoding         : 65001

 Date: 02/09/2025 14:32:14
*/

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ----------------------------
-- Table structure for bots
-- ----------------------------
DROP TABLE IF EXISTS `bots`;
CREATE TABLE `bots` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `token` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='鏈哄櫒浜簍oken';

-- ----------------------------
-- Table structure for jobs
-- ----------------------------
DROP TABLE IF EXISTS `jobs`;
CREATE TABLE `jobs` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `queue` varchar(255) NOT NULL,
  `payload` longtext NOT NULL,
  `attempts` tinyint(3) unsigned NOT NULL,
  `reserved_at` int(10) unsigned DEFAULT NULL,
  `available_at` int(10) unsigned NOT NULL,
  `created_at` int(10) unsigned NOT NULL,
  PRIMARY KEY (`id`),
  KEY `jobs_queue_index` (`queue`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for migrations
-- ----------------------------
DROP TABLE IF EXISTS `migrations`;
CREATE TABLE `migrations` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT,
  `migration` varchar(255) NOT NULL,
  `batch` int(11) NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_admin
-- ----------------------------
DROP TABLE IF EXISTS `t_admin`;
CREATE TABLE `t_admin` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT,
  `name` varchar(50) NOT NULL COMMENT '璐︽埛',
  `account` varchar(50) NOT NULL COMMENT '鐧诲綍鍙?,
  `password` varchar(32) NOT NULL COMMENT '鐢ㄦ埛瀵嗙爜',
  `status` tinyint(1) NOT NULL DEFAULT '1' COMMENT '鏄惁鍚敤',
  `auth` varchar(256) NOT NULL COMMENT '鎺堟潈鐮?,
  `salt` varchar(255) NOT NULL COMMENT '鐩愬€?,
  `expire_time` bigint(13) NOT NULL COMMENT '澶辨晥鏃堕棿',
  `create_by` bigint(20) unsigned NOT NULL COMMENT '鍒涘缓浜?,
  `update_by` bigint(20) unsigned NOT NULL COMMENT '鏇存柊浜?,
  `create_time` datetime NOT NULL COMMENT '鍒涘缓鏃堕棿',
  `update_time` datetime NOT NULL COMMENT '鏇存柊鏃堕棿',
  `is_delete` tinyint(1) NOT NULL DEFAULT '0' COMMENT '鏄惁鍒犻櫎0涓哄惁',
  `google_verify` varchar(255) DEFAULT NULL COMMENT '璋锋瓕楠岃瘉閾炬帴',
  `google_secret` varchar(255) DEFAULT NULL COMMENT '璋锋瓕楠岃瘉',
  `is_admin` tinyint(1) DEFAULT '0' COMMENT '鏄惁瓒呯',
  `role_id` int(11) NOT NULL COMMENT '瑙掕壊ID',
  `dept_id` int(11) NOT NULL COMMENT '閮ㄩ棬ID',
  PRIMARY KEY (`id`) USING BTREE,
  UNIQUE KEY `phone` (`account`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 ROW_FORMAT=COMPACT COMMENT='绠＄悊鍛樿〃';

-- ----------------------------
-- Table structure for t_admin_role
-- ----------------------------
DROP TABLE IF EXISTS `t_admin_role`;
CREATE TABLE `t_admin_role` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(50) NOT NULL COMMENT '鍚嶇О',
  `create_by` int(11) NOT NULL COMMENT '鍒涘缓浜篿d',
  `update_by` int(11) NOT NULL COMMENT '鏇存柊浜篿d',
  `create_time` datetime(3) NOT NULL COMMENT '鍒涘缓鏃堕棿',
  `update_time` datetime(3) NOT NULL COMMENT '鏇存柊鏃堕棿',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8 ROW_FORMAT=COMPACT COMMENT='瑙掕壊琛?;

-- ----------------------------
-- Table structure for t_admin_role_module
-- ----------------------------
DROP TABLE IF EXISTS `t_admin_role_module`;
CREATE TABLE `t_admin_role_module` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT COMMENT '缂栧彿',
  `role_id` int(10) unsigned NOT NULL COMMENT '瑙掕壊id',
  `module` varchar(100) NOT NULL COMMENT '妯″潡鍚嶇О',
  `create_time` datetime NOT NULL COMMENT '鍒涘缓鏃堕棿',
  PRIMARY KEY (`id`) USING BTREE,
  KEY `role_id` (`role_id`,`module`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=13596 DEFAULT CHARSET=utf8mb4 ROW_FORMAT=DYNAMIC COMMENT='绠＄悊鍛樿鑹叉ā鍧楄〃';

-- ----------------------------
-- Table structure for t_category
-- ----------------------------
DROP TABLE IF EXISTS `t_category`;
CREATE TABLE `t_category` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `name` varchar(255) DEFAULT NULL,
  `create_uid` int(11) DEFAULT NULL,
  `status` tinyint(1) DEFAULT '0' COMMENT '鏄惁鍚敤(0鍚敤1绂佺敤)',
  `owner_uid` int(11) DEFAULT NULL COMMENT '鍒嗙被褰掑睘浜?,
  `prefix` varchar(255) DEFAULT NULL COMMENT '鍓嶇紑(鍚岃涓篜,鍏朵粬涓篩)',
  `subscribes` varchar(255) DEFAULT NULL COMMENT '璁㈤槄浜烘暟(1涓?W涓€涓?2涓?-15W,3涓?5W浠ヤ笂)',
  `serial` int(11) DEFAULT NULL COMMENT '鍒嗙粍搴忓彿',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 ROW_FORMAT=DYNAMIC COMMENT='棰戦亾鍒嗙被';

-- ----------------------------
-- Table structure for t_channel
-- ----------------------------
DROP TABLE IF EXISTS `t_channel`;
CREATE TABLE `t_channel` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `category_id` int(11) DEFAULT '0',
  `url` varchar(255) DEFAULT NULL,
  `subscribes` int(11) DEFAULT '0' COMMENT '璁㈤槄浜烘暟',
  `channel_name` varchar(255) DEFAULT NULL COMMENT '棰戦亾鍚嶇О',
  `desc` varchar(255) DEFAULT NULL COMMENT '鎻忚堪',
  `is_update` tinyint(1) NOT NULL DEFAULT '0' COMMENT '鏄惁宸茶幏鍙栦汉鏁?,
  `is_collect` tinyint(1) NOT NULL DEFAULT '0' COMMENT '鏄惁閲囬泦杩?,
  `is_ad_collect` tinyint(1) NOT NULL COMMENT '鏄惁骞垮憡鎴烽噰闆?,
  `ad_content` varchar(255) DEFAULT NULL COMMENT '骞垮憡鍐呭',
  `owner_uid` int(11) NOT NULL COMMENT '鎵€灞炰汉',
  `is_bot` tinyint(2) NOT NULL DEFAULT '0' COMMENT '鏄惁鏄満鍣ㄤ汉',
  `collect_time` datetime NOT NULL ON UPDATE CURRENT_TIMESTAMP COMMENT '閲囬泦鏃堕棿',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_channel_category_ls
-- ----------------------------
DROP TABLE IF EXISTS `t_channel_category_ls`;
CREATE TABLE `t_channel_category_ls` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `category_name` varchar(255) NOT NULL,
  `type` tinyint(1) DEFAULT NULL COMMENT '缁勭被鍨?涓?W涓€涓嬶紝2涓?-15W锛?涓?5W+',
  `owner_uid` int(11) NOT NULL,
  `group_serial` int(11) DEFAULT '0' COMMENT '缁勫彿',
  `serial` int(11) NOT NULL COMMENT '褰撳墠鎵€鍦ㄥ垎缁勫彿',
  `status` tinyint(2) NOT NULL DEFAULT '0',
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_type_i_group_id` (`type`,`group_serial`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_channel_category_trx
-- ----------------------------
DROP TABLE IF EXISTS `t_channel_category_trx`;
CREATE TABLE `t_channel_category_trx` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `category_name` varchar(255) NOT NULL,
  `type` tinyint(1) DEFAULT NULL COMMENT '缁勭被鍨?涓?W涓€涓嬶紝2涓?-15W锛?涓?5W+',
  `owner_uid` int(11) NOT NULL,
  `group_serial` int(11) DEFAULT '0' COMMENT '缁勫彿',
  `serial` int(11) NOT NULL COMMENT '褰撳墠鎵€鍦ㄥ垎缁勫彿',
  `status` tinyint(2) NOT NULL DEFAULT '0',
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_type_i_group_id` (`type`,`group_serial`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_channel_extend
-- ----------------------------
DROP TABLE IF EXISTS `t_channel_extend`;
CREATE TABLE `t_channel_extend` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `url` varchar(255) DEFAULT NULL COMMENT '棰戦亾閾炬帴',
  `channel_id` int(11) DEFAULT '0' COMMENT '棰戦亾ID',
  `num` int(11) DEFAULT '0' COMMENT '璁㈤槄浜烘暟',
  `import_log_id` int(11) NOT NULL DEFAULT '0' COMMENT '瀵煎叆璁板綍ID',
  `desc` varchar(255) DEFAULT NULL,
  `channel_name` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=19010 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_channel_log
-- ----------------------------
DROP TABLE IF EXISTS `t_channel_log`;
CREATE TABLE `t_channel_log` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `category_id` int(11) NOT NULL,
  `ad_channel` varchar(256) NOT NULL,
  `create_time` datetime DEFAULT NULL COMMENT '鍒涘缓鏃堕棿',
  `owner_uid` int(11) NOT NULL,
  `group_id` int(11) NOT NULL DEFAULT '0' COMMENT '缇ょ粍ID',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 ROW_FORMAT=DYNAMIC COMMENT='璁板綍褰撳墠鍒嗙被涓嬬殑棰戦亾鏄惁宸茬粡鍙戝竷杩囧箍鍛?;

-- ----------------------------
-- Table structure for t_channel_ls
-- ----------------------------
DROP TABLE IF EXISTS `t_channel_ls`;
CREATE TABLE `t_channel_ls` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `category_id` int(11) DEFAULT '0',
  `channel_id` varchar(32) DEFAULT NULL COMMENT '棰戦亾ID',
  `url` varchar(255) DEFAULT NULL,
  `subscribes` int(11) DEFAULT '0' COMMENT '璁㈤槄浜烘暟',
  `channel_name` varchar(255) DEFAULT NULL COMMENT '棰戦亾鍚嶇О',
  `source` tinyint(1) DEFAULT '0' COMMENT '鏁版嵁鏉ユ簮0涓洪鏈哄箍鍛?涓哄箍鍛婃埛',
  `desc` varchar(255) DEFAULT NULL COMMENT '鎻忚堪',
  `is_update` tinyint(1) NOT NULL DEFAULT '0' COMMENT '鏄惁宸茶幏鍙栦汉鏁?,
  `is_collect` tinyint(1) NOT NULL DEFAULT '0' COMMENT '鏄惁閲囬泦杩?,
  `ad_content` varchar(255) DEFAULT NULL COMMENT '骞垮憡鍐呭',
  `owner_uid` int(11) NOT NULL COMMENT '鎵€灞炰汉',
  `is_bot` tinyint(2) NOT NULL DEFAULT '0' COMMENT '鏄惁鏄満鍣ㄤ汉',
  `collect_time` datetime NOT NULL ON UPDATE CURRENT_TIMESTAMP COMMENT '閲囬泦鏃堕棿',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=8977 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_channel_ls_trx
-- ----------------------------
DROP TABLE IF EXISTS `t_channel_ls_trx`;
CREATE TABLE `t_channel_ls_trx` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `category_id` int(11) DEFAULT '0',
  `channel_id` varchar(32) DEFAULT NULL COMMENT '棰戦亾ID',
  `url` varchar(255) DEFAULT NULL,
  `subscribes` int(11) DEFAULT '0' COMMENT '璁㈤槄浜烘暟',
  `channel_name` varchar(255) DEFAULT NULL COMMENT '棰戦亾鍚嶇О',
  `source` tinyint(1) DEFAULT '0' COMMENT '鏁版嵁鏉ユ簮0涓洪鏈哄箍鍛?涓哄箍鍛婃埛',
  `desc` varchar(255) DEFAULT NULL COMMENT '鎻忚堪',
  `is_update` tinyint(1) NOT NULL DEFAULT '0' COMMENT '鏄惁宸茶幏鍙栦汉鏁?,
  `is_collect` tinyint(1) NOT NULL DEFAULT '0' COMMENT '鏄惁閲囬泦杩?,
  `ad_content` varchar(255) DEFAULT NULL COMMENT '骞垮憡鍐呭',
  `owner_uid` int(11) NOT NULL COMMENT '鎵€灞炰汉',
  `is_bot` tinyint(2) NOT NULL DEFAULT '0' COMMENT '鏄惁鏄満鍣ㄤ汉',
  `collect_time` datetime NOT NULL ON UPDATE CURRENT_TIMESTAMP COMMENT '閲囬泦鏃堕棿',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_dept
-- ----------------------------
DROP TABLE IF EXISTS `t_dept`;
CREATE TABLE `t_dept` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `parent_id` int(11) NOT NULL COMMENT '涓婄骇閮ㄩ棬ID',
  `name` varchar(255) NOT NULL COMMENT '閮ㄩ棬鍚嶇О',
  `create_by` int(11) NOT NULL,
  `update_by` int(11) NOT NULL,
  `create_time` datetime NOT NULL,
  `update_time` datetime NOT NULL,
  `admin_id` int(11) DEFAULT '0' COMMENT '涓荤ID',
  PRIMARY KEY (`id`),
  KEY `idx_parent_id_i_name` (`parent_id`,`name`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COMMENT='閮ㄩ棬鏁版嵁琛?;

-- ----------------------------
-- Table structure for t_group_cooldown
-- ----------------------------
DROP TABLE IF EXISTS `t_group_cooldown`;
CREATE TABLE `t_group_cooldown` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `group_url` varchar(255) NOT NULL,
  `reason` varchar(64) DEFAULT NULL,
  `cooldown_until` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `group_url` (`group_url`)
) ENGINE=InnoDB AUTO_INCREMENT=29 DEFAULT CHARSET=utf8mb4 COMMENT='缇ょ粍鍐峰嵈鏃堕棿';

-- ----------------------------
-- Table structure for t_import_error_log
-- ----------------------------
DROP TABLE IF EXISTS `t_import_error_log`;
CREATE TABLE `t_import_error_log` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `import_log_id` int(11) DEFAULT NULL,
  `error_type` tinyint(2) DEFAULT NULL,
  `value` text,
  `row_no` int(11) DEFAULT NULL,
  `create_uid` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_import_log
-- ----------------------------
DROP TABLE IF EXISTS `t_import_log`;
CREATE TABLE `t_import_log` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `file_name` varchar(32) DEFAULT NULL,
  `status` tinyint(2) DEFAULT '1' COMMENT '1鏈鐞?瀵煎叆涓?瀵煎叆瀹屾垚4瀵煎叆澶辫触',
  `source` tinyint(2) DEFAULT '0' COMMENT '0涓洪閬撻噰闆嗘簮瀵煎叆锛?涓洪閬揑D杞崲瀵煎叆',
  `file_url` varchar(255) DEFAULT NULL COMMENT '鏂囦欢鍚?,
  `total_rows` int(11) DEFAULT NULL COMMENT '鎬昏鏁?,
  `create_time` datetime DEFAULT NULL,
  `update_time` datetime DEFAULT NULL,
  `create_uid` int(11) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_invite_group
-- ----------------------------
DROP TABLE IF EXISTS `t_invite_group`;
CREATE TABLE `t_invite_group` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `url` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '鐩爣缇ょ粍',
  `username` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '缇ょ粍鍚嶇О',
  `telegram` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '缇ょ粍绠＄悊鍛榯elegram',
  `in_group` tinyint(1) DEFAULT NULL COMMENT '鏄惁鍦ㄧ兢缁?,
  `status` tinyint(1) DEFAULT NULL COMMENT '鏄惁鍚敤',
  `can_invited` tinyint(1) DEFAULT NULL COMMENT '鏄惁姝ｅ父',
  `remark` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '澶囨敞',
  `current_count` int(11) DEFAULT '0' COMMENT '褰撳墠閭€璇蜂汉鏁?,
  `owner_uid` int(11) DEFAULT '0' COMMENT '鎷ユ湁鑰?,
  `total_invite_count` int(11) DEFAULT NULL COMMENT '鎬婚個璇蜂汉鏁?,
  `admin_id` int(11) DEFAULT NULL COMMENT '绠＄悊鍛業D',
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin ROW_FORMAT=DYNAMIC COMMENT='鐩爣缇ょ粍';

-- ----------------------------
-- Table structure for t_invite_record
-- ----------------------------
DROP TABLE IF EXISTS `t_invite_record`;
CREATE TABLE `t_invite_record` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT '涓婚敭ID',
  `group_url` varchar(500) NOT NULL COMMENT '鐩爣缇ょ粍URL',
  `session_telephone` varchar(64) NOT NULL COMMENT '鎵ц閭€璇风殑session鐢佃瘽鍙风爜',
  `target_username` varchar(100) NOT NULL COMMENT '琚個璇风殑鐩爣鐢ㄦ埛鍚?,
  `invite_time` datetime NOT NULL COMMENT '閭€璇锋墽琛屾椂闂?,
  `status` varchar(50) NOT NULL COMMENT '閭€璇风姸鎬侊細success/failed/privacy_restricted/user_deactivated/flood_wait/peer_flood',
  `error_message` text COMMENT '閿欒淇℃伅锛堝鏋滃け璐ワ級',
  `owner_uid` int(11) DEFAULT '0' COMMENT ' 鎷ユ湁鑰?,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '璁板綍鍒涘缓鏃堕棿',
  PRIMARY KEY (`id`),
  KEY `idx_group_url` (`group_url`(255)),
  KEY `idx_session_telephone` (`session_telephone`),
  KEY `idx_target_username` (`target_username`),
  KEY `idx_invite_time` (`invite_time`),
  KEY `idx_status` (`status`),
  KEY `idx_group_session_time` (`group_url`(255),`session_telephone`,`invite_time`)
) ENGINE=InnoDB AUTO_INCREMENT=72 DEFAULT CHARSET=utf8mb4 COMMENT='閭€璇疯褰曡〃锛氳褰曠兢缁勯個璇锋搷浣滅殑璇︾粏淇℃伅';

-- ----------------------------
-- Table structure for t_invite_rules
-- ----------------------------
DROP TABLE IF EXISTS `t_invite_rules`;
CREATE TABLE `t_invite_rules` (
  `id` int(11) NOT NULL,
  `min_deply` int(11) DEFAULT '0' COMMENT '鏈€灏忛殢鏈烘椂闂?,
  `max_deply` int(11) DEFAULT '0' COMMENT '鏈€澶ч殢鏈轰簨浠?,
  `limit` tinyint(4) DEFAULT '0' COMMENT '姣忎釜鍙锋瘡澶╅檺鍒舵媺鍑犱汉',
  `invite_deply` int(11) DEFAULT '0' COMMENT '杩涚兢鍚庨棿闅旀椂闂?,
  `max_invite` int(11) DEFAULT '0' COMMENT '鍗曡处鎴锋渶澶ф媺浜烘暟',
  `max_ip` tinyint(2) DEFAULT '4' COMMENT '鍏辩敤IP璐︽埛鏁?,
  `owner_uid` int(11) DEFAULT NULL COMMENT '鎷ユ湁鑰?,
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin ROW_FORMAT=DYNAMIC;

-- ----------------------------
-- Table structure for t_invite_users
-- ----------------------------
DROP TABLE IF EXISTS `t_invite_users`;
CREATE TABLE `t_invite_users` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `username` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '鐢ㄦ埛鍚?,
  `status` tinyint(1) DEFAULT '0' COMMENT '0寰呯‘瀹?宸查個璇?闅愮璁剧疆3涓嶅瓨鍦?,
  `is_invited` tinyint(1) DEFAULT '0' COMMENT '宸查噰闆?宸查噰闆?,
  `owner_uid` int(11) DEFAULT '0' COMMENT '鎷ユ湁鑰?,
  PRIMARY KEY (`id`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=65917 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin ROW_FORMAT=DYNAMIC COMMENT='寰呴個璇蜂汉鍛?;

-- ----------------------------
-- Table structure for t_login_log
-- ----------------------------
DROP TABLE IF EXISTS `t_login_log`;
CREATE TABLE `t_login_log` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL COMMENT '浜哄憳ID',
  `login_ip` varchar(255) NOT NULL COMMENT '鐧诲綍IP',
  `login_time` datetime NOT NULL COMMENT '鐧诲綍鏃堕棿',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4;

-- ----------------------------
-- Table structure for t_proxy
-- ----------------------------
DROP TABLE IF EXISTS `t_proxy`;
CREATE TABLE `t_proxy` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `host` varchar(255) COLLATE utf8mb4_bin NOT NULL COMMENT 'IP鎴栧煙鍚?,
  `port` varchar(255) COLLATE utf8mb4_bin NOT NULL COMMENT '绔彛',
  `username` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '鐢ㄦ埛鍚?,
  `password` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '瀵嗙爜',
  `type` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '绫诲瀷',
  `secret` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT 'MTproto瀵嗛挜妯″紡',
  `owner_uid` int(11) DEFAULT '0' COMMENT '鎷ユ湁鑰?,
  `status` tinyint(1) DEFAULT '1' COMMENT '鐘舵€侀粯璁ゅ惎鐢?',
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_unique` (`host`) USING BTREE
) ENGINE=InnoDB AUTO_INCREMENT=35 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- ----------------------------
-- Table structure for t_telegram_user_msg
-- ----------------------------
DROP TABLE IF EXISTS `t_telegram_user_msg`;
CREATE TABLE `t_telegram_user_msg` (
  `id` int(11) NOT NULL,
  `user_id` int(11) DEFAULT NULL,
  `msg` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '娑堟伅',
  `add_time` int(11) DEFAULT NULL COMMENT '閲囬泦鏃堕棿',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- ----------------------------
-- Table structure for t_telegram_users
-- ----------------------------
DROP TABLE IF EXISTS `t_telegram_users`;
CREATE TABLE `t_telegram_users` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `username` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL,
  `nick_name` varchar(64) COLLATE utf8mb4_bin DEFAULT NULL,
  `group_id` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL,
  `add_time` int(11) DEFAULT NULL,
  `telegram_uid` int(11) DEFAULT NULL COMMENT '鐢垫姤ID',
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_unique_username` (`username`) USING BTREE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- ----------------------------
-- Table structure for telegram_invite_record
-- ----------------------------
DROP TABLE IF EXISTS `telegram_invite_record`;
CREATE TABLE `telegram_invite_record` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `telegram` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL,
  `date` date DEFAULT NULL COMMENT '鎷変汉鏃堕棿',
  `invite_count` int(11) DEFAULT NULL COMMENT '浠婃棩鎷夊彇浜烘暟',
  `owner_uid` int(11) DEFAULT '0' COMMENT '鎷ユ湁鑰?,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uniq_telegram_date` (`telegram`,`date`)
) ENGINE=InnoDB AUTO_INCREMENT=14 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='姣忎釜鍙锋媺浜鸿褰?;

-- ----------------------------
-- Table structure for telegram_sessions
-- ----------------------------
DROP TABLE IF EXISTS `telegram_sessions`;
CREATE TABLE `telegram_sessions` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `telephone` varchar(255) COLLATE utf8mb4_bin NOT NULL,
  `username` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL,
  `is_admin` tinyint(1) DEFAULT '0' COMMENT '鏄惁绠＄悊鍛?涓虹鐞嗗憳',
  `is_login` tinyint(1) DEFAULT '0' COMMENT '鏄惁宸茬櫥闄?,
  `last_used` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL,
  `last_error` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '涓婃閿欒',
  `login_ip` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '杩炴帴IP',
  `group_id` int(11) DEFAULT '0' COMMENT '鎵€灞炵洰鏍囩兢缁?,
  `status` tinyint(1) DEFAULT NULL COMMENT '鐘舵€?绂佺敤锛?姝ｅ父2 Flood 3',
  `safe_password` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '涓ゆ楠岃瘉瀵嗙爜涓昏鏄鐞嗚处鎴烽渶瑕?,
  `owner_uid` int(11) DEFAULT '0' COMMENT '鎷ユ湁鑰?,
  `error_count` tinyint(4) DEFAULT '0' COMMENT '閿欒娆℃暟',
  `first_name` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '鍚?,
  `last_name` varchar(255) COLLATE utf8mb4_bin DEFAULT NULL COMMENT '濮?,
  `in_group` tinyint(1) DEFAULT '0' COMMENT '鏄惁宸插叆缇?寰呯‘璁?宸插叆缇?鏈叆缇?,
  PRIMARY KEY (`id`),
  UNIQUE KEY `idx_telephone` (`telephone`) USING BTREE,
  KEY `idx_login_ip` (`login_ip`),
  KEY `idx_status_login_ip` (`status`,`login_ip`)
) ENGINE=InnoDB AUTO_INCREMENT=118 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- ----------------------------
