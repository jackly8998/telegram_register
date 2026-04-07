#!/bin/bash
#
# 守护进程启动脚本
# 简化守护进程管理的Shell脚本
#

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 项目根目录
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

# 检查Python环境
check_python() {
    if ! command -v python3 &> /dev/null; then
        echo -e "${RED}❌ Python3 未安装${NC}"
        exit 1
    fi
    
    # 检查必要的Python包
    if ! python3 -c "import telethon" &> /dev/null; then
        echo -e "${YELLOW}⚠️  缺少必要的Python包，正在安装...${NC}"
        pip3 install -r requirements.txt
    fi
}

# 显示帮助信息
show_help() {
    echo -e "${BLUE}守护进程管理脚本${NC}"
    echo
    echo "用法: $0 [操作] [守护进程名]"
    echo
    echo "操作:"
    echo "  start     启动守护进程"
    echo "  stop      停止守护进程"
    echo "  restart   重启守护进程"
    echo "  status    查看状态"
    echo "  logs      查看日志"
    echo "  install   安装依赖"
    echo "  help      显示帮助"
    echo
    echo "守护进程名:"
    echo "  invite    邀请守护进程"
    echo "  listener  消息监听守护进程"
    echo "  all       所有守护进程"
    echo
    echo "示例:"
    echo "  $0 start invite     # 启动邀请进程"
    echo "  $0 stop all         # 停止所有进程"
    echo "  $0 status           # 查看所有进程状态"
    echo "  $0 logs invite 100  # 查看邀请进程最近100行日志"
}

# 启动守护进程
start_daemon() {
    local daemon_name="$1"
    echo -e "${BLUE}🚀 启动守护进程: $daemon_name${NC}"
    python3 daemon_manager.py start "$daemon_name"
}

# 停止守护进程
stop_daemon() {
    local daemon_name="$1"
    echo -e "${YELLOW}⏹️  停止守护进程: $daemon_name${NC}"
    python3 daemon_manager.py stop "$daemon_name"
}

# 重启守护进程
restart_daemon() {
    local daemon_name="$1"
    echo -e "${BLUE}🔄 重启守护进程: $daemon_name${NC}"
    python3 daemon_manager.py restart "$daemon_name"
}

# 查看状态
show_status() {
    echo -e "${GREEN}📊 守护进程状态${NC}"
    python3 daemon_manager.py status
}

# 查看日志
show_logs() {
    local daemon_name="$1"
    local lines="${2:-50}"
    echo -e "${GREEN}📄 查看日志: $daemon_name (最近 $lines 行)${NC}"
    python3 daemon_manager.py logs "$daemon_name" --lines "$lines"
}

# 安装依赖
install_deps() {
    echo -e "${BLUE}📦 安装依赖包${NC}"
    
    # 检查requirements.txt
    if [ ! -f "requirements.txt" ]; then
        echo -e "${RED}❌ requirements.txt 不存在${NC}"
        exit 1
    fi
    
    # 安装Python依赖
    echo "安装Python依赖..."
    pip3 install -r requirements.txt
    
    echo -e "${GREEN}✅ 依赖安装完成${NC}"
}

# 快速启动所有服务
quick_start() {
    echo -e "${BLUE}🚀 快速启动所有服务${NC}"
    
    # 检查环境
    check_python
    
    # 启动所有守护进程
    start_daemon "all"
    
    # 显示状态
    echo
    show_status
}

# 主逻辑
main() {
    local action="$1"
    local daemon_name="$2"
    local param3="$3"
    
    case "$action" in
        "start")
            check_python
            if [ -z "$daemon_name" ]; then
                echo -e "${RED}❌ 请指定守护进程名称${NC}"
                show_help
                exit 1
            fi
            start_daemon "$daemon_name"
            ;;
        "stop")
            if [ -z "$daemon_name" ]; then
                echo -e "${RED}❌ 请指定守护进程名称${NC}"
                show_help
                exit 1
            fi
            stop_daemon "$daemon_name"
            ;;
        "restart")
            check_python
            if [ -z "$daemon_name" ]; then
                echo -e "${RED}❌ 请指定守护进程名称${NC}"
                show_help
                exit 1
            fi
            restart_daemon "$daemon_name"
            ;;
        "status")
            show_status
            ;;
        "logs")
            if [ -z "$daemon_name" ]; then
                echo -e "${RED}❌ 请指定守护进程名称${NC}"
                show_help
                exit 1
            fi
            show_logs "$daemon_name" "$param3"
            ;;
        "install")
            install_deps
            ;;
        "quick")
            quick_start
            ;;
        "help"|"-h"|"--help")
            show_help
            ;;
        "")
            show_help
            ;;
        *)
            echo -e "${RED}❌ 未知操作: $action${NC}"
            show_help
            exit 1
            ;;
    esac
}

# 执行主函数
main "$@"
