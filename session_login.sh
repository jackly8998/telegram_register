#!/bin/bash

# Telegram Session Login Shell Script
# 用于调用 session_login.py 脚本的通用shell脚本

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/session_login.py"

# 检查Python脚本是否存在
if [ ! -f "$PYTHON_SCRIPT" ]; then
    echo "错误: session_login.py 脚本不存在: $PYTHON_SCRIPT"
    exit 1
fi

# 检查Python脚本是否有执行权限
if [ ! -x "$PYTHON_SCRIPT" ]; then
    chmod +x "$PYTHON_SCRIPT"
fi

# 检查参数数量
if [ $# -lt 2 ]; then
    echo "用法: $0 <action> <session_id> [phone_number] [verification_code] [phone_code_hash] [two_fa_password]"
    echo ""
    echo "操作说明:"
    echo "  send_code    - 发送验证码到指定手机号"
    echo "  verify_code  - 验证用户输入的验证码"
    echo ""
    echo "示例:"
    echo "  $0 send_code my_session +8613800138000"
    echo "  $0 verify_code my_session +8613800138000 123456 abc123def"
    echo "  $0 verify_code my_session +8613800138000 123456 abc123def 2fa_password"
    exit 1
fi

# 获取参数
ACTION="$1"
SESSION_ID="$2"
PHONE_NUMBER="$3"
VERIFICATION_CODE="$4"
PHONE_CODE_HASH="$5"
TWO_FA_PASSWORD="$6"

# 切换到脚本目录
cd "$SCRIPT_DIR"

# 检查Python环境
if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到 python3 命令"
    exit 1
fi

# 根据操作类型执行不同的命令
case "$ACTION" in
    "send_code")
        if [ -z "$PHONE_NUMBER" ]; then
            echo "错误: 发送验证码需要提供手机号"
            exit 1
        fi
        echo "执行: python3 session_login.py send_code $SESSION_ID $PHONE_NUMBER"
        python3 session_login.py send_code "$SESSION_ID" "$PHONE_NUMBER"
        ;;
        
    "verify_code")
        if [ -z "$PHONE_NUMBER" ] || [ -z "$VERIFICATION_CODE" ] || [ -z "$PHONE_CODE_HASH" ]; then
            echo "错误: 验证验证码需要提供手机号、验证码和phone_code_hash"
            exit 1
        fi
        
        if [ -n "$TWO_FA_PASSWORD" ]; then
            echo "执行: python3 session_login.py verify_code $SESSION_ID $PHONE_NUMBER $VERIFICATION_CODE $PHONE_CODE_HASH $TWO_FA_PASSWORD"
            python3 session_login.py verify_code "$SESSION_ID" "$PHONE_NUMBER" "$VERIFICATION_CODE" "$PHONE_CODE_HASH" "$TWO_FA_PASSWORD"
        else
            echo "执行: python3 session_login.py verify_code $SESSION_ID $PHONE_NUMBER $VERIFICATION_CODE $PHONE_CODE_HASH"
            python3 session_login.py verify_code "$SESSION_ID" "$PHONE_NUMBER" "$VERIFICATION_CODE" "$PHONE_CODE_HASH"
        fi
        ;;
        
    *)
        echo "错误: 不支持的操作 '$ACTION'"
        echo "支持的操作: send_code, verify_code"
        exit 1
        ;;
esac

# 返回Python脚本的退出码
exit $?
