"""
Telegram authentication service.
Centralizes code-login and 2FA handling logic.
"""

from typing import Any, Dict, Optional

from telethon.errors import PhoneCodeInvalidError, SessionPasswordNeededError


async def login_with_code(
    client,
    *,
    phone_number: str,
    verification_code: str,
    phone_code_hash: str,
    two_fa_password: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Sign in with verification code and optional 2FA password.

    Returns:
        {
            "success": bool,
            "need_2fa": bool,
            "message": str,
            "user": Optional[user_object],
        }
    """
    try:
        await client.sign_in(
            phone=phone_number,
            code=verification_code,
            phone_code_hash=phone_code_hash,
        )
        user = await client.get_me()
        return {
            "success": True,
            "need_2fa": False,
            "message": "登录成功",
            "user": user,
        }
    except PhoneCodeInvalidError:
        return {
            "success": False,
            "need_2fa": False,
            "message": "验证码错误",
            "user": None,
        }
    except SessionPasswordNeededError:
        if not two_fa_password:
            return {
                "success": False,
                "need_2fa": True,
                "message": "需要两步验证密码",
                "user": None,
            }
        try:
            await client.sign_in(password=two_fa_password)
            user = await client.get_me()
            return {
                "success": True,
                "need_2fa": False,
                "message": "登录成功（两步验证）",
                "user": user,
            }
        except Exception as e:
            return {
                "success": False,
                "need_2fa": False,
                "message": f"两步验证失败: {e}",
                "user": None,
            }
    except Exception as e:
        return {
            "success": False,
            "need_2fa": False,
            "message": f"验证验证码失败: {e}",
            "user": None,
        }
