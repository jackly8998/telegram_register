ALTER TABLE telegram_sessions
  ADD COLUMN runtime_status VARCHAR(32) NOT NULL DEFAULT 'idle' COMMENT 'idle/busy/cooldown/dead/banned' AFTER status,
  ADD COLUMN health_score INT NOT NULL DEFAULT 100 AFTER runtime_status,
  ADD COLUMN cooldown_until DATETIME NULL AFTER health_score,
  ADD COLUMN current_task_id BIGINT NULL AFTER cooldown_until,
  ADD COLUMN success_count INT NOT NULL DEFAULT 0 AFTER current_task_id,
  ADD COLUMN fail_count INT NOT NULL DEFAULT 0 AFTER success_count,
  ADD COLUMN last_health_check DATETIME NULL AFTER fail_count;

CREATE INDEX idx_runtime_status ON telegram_sessions(runtime_status);
CREATE INDEX idx_cooldown_until ON telegram_sessions(cooldown_until);
CREATE INDEX idx_current_task_id ON telegram_sessions(current_task_id);

CREATE TABLE IF NOT EXISTS task_queue (
  id BIGINT NOT NULL AUTO_INCREMENT,
  task_type VARCHAR(64) NOT NULL COMMENT 'invite_campaign/login_check/session_health/...',
  payload JSON NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'pending' COMMENT 'pending/running/success/failed/cancelled',
  account_id INT NULL,
  priority INT NOT NULL DEFAULT 100,
  retry_count INT NOT NULL DEFAULT 0,
  max_retries INT NOT NULL DEFAULT 3,
  scheduled_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  started_at DATETIME NULL,
  finished_at DATETIME NULL,
  error_message TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_status_scheduled (status, scheduled_at),
  KEY idx_account_id (account_id),
  KEY idx_task_type (task_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='通用任务队列表';

CREATE TABLE IF NOT EXISTS session_health_log (
  id BIGINT NOT NULL AUTO_INCREMENT,
  session_id INT NOT NULL,
  telephone VARCHAR(255) NOT NULL,
  old_runtime_status VARCHAR(32) NULL,
  new_runtime_status VARCHAR(32) NOT NULL,
  old_health_score INT NULL,
  new_health_score INT NOT NULL,
  detail TEXT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_session_id_created_at (session_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='会话健康检查日志';