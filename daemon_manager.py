#!/usr/bin/env python3
"""
守护进程管理器
支持启动、停止、监控多个Python进程
"""

import asyncio
import json
import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

IS_WINDOWS = os.name == 'nt'

class DaemonManager:
    """守护进程管理器"""
    
    def __init__(self):
        self.pid_dir = Path('pids')
        self.log_dir = Path('logs')
        self.config_file = Path('daemon_config.json')
        
        # 创建必要目录
        self.pid_dir.mkdir(exist_ok=True)
        self.log_dir.mkdir(exist_ok=True)
        
        # 配置日志
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.log_dir / 'daemon_manager.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
        # 守护进程配置
        self.daemons = {
            'invite': {
                'script': 'start_invite.py',
                'pid_file': self.pid_dir / 'invite.pid',
                'log_file': self.log_dir / 'invite_daemon.log',
                'description': '邀请守护进程',
                'auto_restart': True
            },
            'listener': {
                'script': 'message_listener.py',
                'pid_file': self.pid_dir / 'listener.pid',
                'log_file': self.log_dir / 'listener_daemon.log',
                'description': '消息监听守护进程',
                'auto_restart': True
            }
        }
    
    def is_process_running(self, pid: int) -> bool:
        """检查进程是否运行"""
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    
    def get_daemon_status(self, daemon_name: str) -> Dict:
        """获取守护进程状态"""
        if daemon_name not in self.daemons:
            return {'status': 'unknown', 'error': 'Unknown daemon'}
        
        daemon = self.daemons[daemon_name]
        pid_file = daemon['pid_file']
        
        if not pid_file.exists():
            return {'status': 'stopped', 'pid': None}
        
        try:
            with open(pid_file, 'r') as f:
                pid = int(f.read().strip())
            
            if self.is_process_running(pid):
                return {'status': 'running', 'pid': pid}
            else:
                # PID文件存在但进程不存在，清理PID文件
                pid_file.unlink()
                return {'status': 'stopped', 'pid': None}
        except Exception as e:
            return {'status': 'error', 'error': str(e)}
    
    def start_daemon(self, daemon_name: str) -> bool:
        """启动守护进程"""
        if daemon_name not in self.daemons:
            self.logger.error(f"未知的守护进程: {daemon_name}")
            return False
        
        daemon = self.daemons[daemon_name]
        status = self.get_daemon_status(daemon_name)
        
        if status['status'] == 'running':
            self.logger.info(f"守护进程 {daemon_name} 已在运行 (PID: {status['pid']})")
            return True
        
        try:
            # 启动进程
            script_path = Path(daemon['script'])
            if not script_path.exists():
                self.logger.error(f"脚本文件不存在: {script_path}")
                return False
            
            log_file = daemon['log_file']
            
            cmd = [sys.executable, str(script_path)]

            with open(log_file, 'a') as log_f:
                if IS_WINDOWS:
                    process = subprocess.Popen(
                        cmd,
                        stdout=log_f,
                        stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS,
                        close_fds=True
                    )
                else:
                    process = subprocess.Popen(
                        cmd,
                        stdout=log_f,
                        stderr=subprocess.STDOUT,
                        preexec_fn=os.setpgrp
                    )
            
            # 等待一小段时间确保进程启动
            time.sleep(2)
            
            if process.poll() is None:
                # 进程仍在运行，保存PID
                with open(daemon['pid_file'], 'w') as f:
                    f.write(str(process.pid))
                
                self.logger.info(f"守护进程 {daemon_name} 启动成功 (PID: {process.pid})")
                return True
            else:
                self.logger.error(f"守护进程 {daemon_name} 启动失败")
                return False
                
        except Exception as e:
            self.logger.error(f"启动守护进程 {daemon_name} 时出错: {e}")
            return False
    
    def stop_daemon(self, daemon_name: str) -> bool:
        """停止守护进程"""
        if daemon_name not in self.daemons:
            self.logger.error(f"未知的守护进程: {daemon_name}")
            return False
        
        daemon = self.daemons[daemon_name]
        status = self.get_daemon_status(daemon_name)
        
        if status['status'] != 'running':
            self.logger.info(f"守护进程 {daemon_name} 未运行")
            return True
        
        try:
            pid = status['pid']
            
            # Windows 优先使用 taskkill 结束整个进程树；Unix 使用信号
            if IS_WINDOWS:
                subprocess.run(
                    ['taskkill', '/PID', str(pid), '/F', '/T'],
                    check=False,
                    capture_output=True
                )
            else:
                os.kill(pid, signal.SIGTERM)
            
            # 等待进程结束
            for _ in range(10):
                if not self.is_process_running(pid):
                    break
                time.sleep(1)
            
            # 如果进程仍在运行，强制终止
            if self.is_process_running(pid):
                if IS_WINDOWS:
                    subprocess.run(
                        ['taskkill', '/PID', str(pid), '/F', '/T'],
                        check=False,
                        capture_output=True
                    )
                else:
                    os.kill(pid, signal.SIGKILL)
                time.sleep(1)
            
            # 清理PID文件
            if daemon['pid_file'].exists():
                daemon['pid_file'].unlink()
            
            self.logger.info(f"守护进程 {daemon_name} 已停止")
            return True
            
        except Exception as e:
            self.logger.error(f"停止守护进程 {daemon_name} 时出错: {e}")
            return False
    
    def restart_daemon(self, daemon_name: str) -> bool:
        """重启守护进程"""
        self.logger.info(f"重启守护进程 {daemon_name}")
        self.stop_daemon(daemon_name)
        time.sleep(2)
        return self.start_daemon(daemon_name)
    
    def status_all(self) -> Dict:
        """获取所有守护进程状态"""
        status = {}
        for daemon_name in self.daemons.keys():
            status[daemon_name] = self.get_daemon_status(daemon_name)
        return status
    
    def start_all(self) -> bool:
        """启动所有守护进程"""
        success = True
        for daemon_name in self.daemons.keys():
            if not self.start_daemon(daemon_name):
                success = False
        return success
    
    def stop_all(self) -> bool:
        """停止所有守护进程"""
        success = True
        for daemon_name in self.daemons.keys():
            if not self.stop_daemon(daemon_name):
                success = False
        return success
    
    def print_status(self):
        """打印守护进程状态"""
        print("\n📊 守护进程状态:")
        print("-" * 60)
        
        status_all = self.status_all()
        for daemon_name, status in status_all.items():
            daemon = self.daemons[daemon_name]
            status_emoji = {
                'running': '🟢',
                'stopped': '🔴',
                'error': '❌',
                'unknown': '❓'
            }.get(status['status'], '❓')
            
            print(f"{status_emoji} {daemon_name}: {daemon['description']}")
            print(f"   状态: {status['status']}")
            if status.get('pid'):
                print(f"   PID: {status['pid']}")
            if status.get('error'):
                print(f"   错误: {status['error']}")
            print(f"   脚本: {daemon['script']}")
            print(f"   日志: {daemon['log_file']}")
            print()
    
    def show_logs(self, daemon_name: str, lines: int = 50):
        """显示守护进程日志"""
        if daemon_name not in self.daemons:
            print(f"❌ 未知的守护进程: {daemon_name}")
            return
        
        log_file = self.daemons[daemon_name]['log_file']
        if not log_file.exists():
            print(f"❌ 日志文件不存在: {log_file}")
            return
        
        print(f"\n📄 {daemon_name} 最近 {lines} 行日志:")
        print("-" * 60)
        
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                all_lines = f.readlines()
                recent_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines
                
                for line in recent_lines:
                    print(line.rstrip())
        except Exception as e:
            print(f"❌ 读取日志失败: {e}")

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='守护进程管理器')
    parser.add_argument('action', choices=['start', 'stop', 'restart', 'status', 'logs'], 
                       help='操作类型')
    parser.add_argument('daemon', nargs='?', choices=['invite', 'listener', 'all'],
                       help='守护进程名称')
    parser.add_argument('--lines', type=int, default=50,
                       help='显示日志行数 (仅用于logs操作)')
    
    args = parser.parse_args()
    
    manager = DaemonManager()
    
    if args.action == 'status':
        manager.print_status()
        return 0
    
    if args.action == 'logs':
        if not args.daemon or args.daemon == 'all':
            print("❌ logs操作需要指定具体的守护进程名称")
            return 1
        manager.show_logs(args.daemon, args.lines)
        return 0
    
    if not args.daemon:
        print("❌ 需要指定守护进程名称或使用 'all'")
        return 1
    
    if args.daemon == 'all':
        if args.action == 'start':
            success = manager.start_all()
        elif args.action == 'stop':
            success = manager.stop_all()
        elif args.action == 'restart':
            success = manager.stop_all()
            time.sleep(2)
            success = manager.start_all()
        else:
            print(f"❌ 不支持的操作: {args.action}")
            return 1
    else:
        if args.action == 'start':
            success = manager.start_daemon(args.daemon)
        elif args.action == 'stop':
            success = manager.stop_daemon(args.daemon)
        elif args.action == 'restart':
            success = manager.restart_daemon(args.daemon)
        else:
            print(f"❌ 不支持的操作: {args.action}")
            return 1
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
