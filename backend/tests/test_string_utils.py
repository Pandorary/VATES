"""
reverse_string 单元测试

覆盖场景：
1. 空字符串
2. 单字符
3. 普通 ASCII 字符串
4. 回文字符串（自反性边界）
5. 含空格字符串
6. 纯中文字符串
7. 中英混合字符串
8. 含标点字符串

pyproject.toml 已配置 pythonpath = [".", "backend"]，
可直接 from app.services.string_utils import reverse_string。
"""
from app.services.string_utils import reverse_string


class TestReverseString:
    """reverse_string 函数的单元测试"""

    def test_empty_string(self):
        """空字符串反转后仍为空字符串"""
        assert reverse_string("") == ""

    def test_single_character(self):
        """单字符反转后仍为自身"""
        assert reverse_string("a") == "a"

    def test_normal_ascii(self):
        """普通 ASCII 字符串反转：hello -> olleh"""
        assert reverse_string("hello") == "olleh"

    def test_palindrome(self):
        """回文字符串反转后保持不变：abcba -> abcba"""
        assert reverse_string("abcba") == "abcba"

    def test_string_with_spaces(self):
        """含空格字符串反转：hello world -> dlrow olleh"""
        assert reverse_string("hello world") == "dlrow olleh"

    def test_chinese_string(self):
        """纯中文字符串反转：你好世界 -> 界世好你"""
        assert reverse_string("你好世界") == "界世好你"

    def test_mixed_chinese_ascii(self):
        """中英混合字符串反转：abc你好 -> 好你cba"""
        assert reverse_string("abc你好") == "好你cba"

    def test_string_with_punctuation(self):
        """含标点字符串反转：a,b,c -> c,b,a"""
        assert reverse_string("a,b,c") == "c,b,a"
