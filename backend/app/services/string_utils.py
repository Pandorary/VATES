"""字符串工具模块"""


def reverse_string(s: str) -> str:
    """将输入字符串反转后返回。

    使用 Python 切片 s[::-1] 按码位反转，正确处理 ASCII 与中文。

    Args:
        s: 待反转的字符串

    Returns:
        反转后的字符串
    """
    return s[::-1]
