"""Tests for core/validator.py - the AST-based safety check on generated
code, run before anything is ever executed."""
import unittest

from core.validator import ValidationError, validate_code


class TestValidateCode(unittest.TestCase):

    def test_valid_code_passes(self):
        validate_code(
            "result = df.groupby('Region')['Revenue'].sum()",
            allowed_columns=["Region", "Revenue"],
        )

    def test_rejects_import(self):
        with self.assertRaises(ValidationError):
            validate_code("import os\nresult = 1", allowed_columns=["Revenue"])

    def test_rejects_banned_name(self):
        with self.assertRaises(ValidationError):
            validate_code("result = open('x.txt')", allowed_columns=[])

    def test_rejects_banned_attribute(self):
        with self.assertRaises(ValidationError):
            validate_code("result = df.to_csv('out.csv')", allowed_columns=["Revenue"])

    def test_rejects_function_definition(self):
        with self.assertRaises(ValidationError):
            validate_code("def f():\n    return 1\nresult = f()", allowed_columns=[])

    def test_rejects_lambda(self):
        with self.assertRaises(ValidationError):
            validate_code("result = (lambda x: x)(1)", allowed_columns=[])

    def test_rejects_unknown_column(self):
        with self.assertRaises(ValidationError):
            validate_code("result = df['NotAColumn'].sum()", allowed_columns=["Revenue"])

    def test_rejects_oversized_code(self):
        with self.assertRaises(ValidationError):
            validate_code("result = 1 #" + ("x" * 5000), allowed_columns=[], max_chars=100)

    def test_rejects_empty_code(self):
        with self.assertRaises(ValidationError):
            validate_code("   ", allowed_columns=[])

    def test_rejects_dunder_access(self):
        with self.assertRaises(ValidationError):
            validate_code("result = df.__class__", allowed_columns=[])

    def test_rejects_syntax_error(self):
        with self.assertRaises(ValidationError):
            validate_code("result = df[", allowed_columns=[])

    def test_error_message_lists_available_columns(self):
        with self.assertRaises(ValidationError) as ctx:
            validate_code("result = df['Nope'].sum()", allowed_columns=["Revenue", "Region"])
        self.assertIn("Revenue", str(ctx.exception))
        self.assertIn("Region", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
