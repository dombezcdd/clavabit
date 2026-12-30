"""Check actual ordering of menu dispatch in the group text router."""
import ast
import unittest
from pathlib import Path


class MenuDispatch(unittest.TestCase):
    def test_group_menu_input_is_ready(self):
        path = Path(__file__).resolve().parents[1] / "handlers/router.py"
        if not path.exists():
            path = path.parents[1] / "src/handlers/router.py"
        root = ast.parse(path.read_text(encoding="utf-8"))
        fn = next(node for node in root.body if getattr(node,"name",None) == "on_text")
        menu = next(stmt for stmt in fn.body if isinstance(stmt, ast.If)
                    and any(isinstance(c,ast.Constant) and c.value == "главное меню"
                            for c in ast.walk(stmt.test)))
        initialized = {t.id for stmt in fn.body if isinstance(stmt, ast.Assign)
                       and stmt.lineno < menu.lineno for t in stmt.targets if isinstance(t, ast.Name)}
        used = {n.id for n in ast.walk(menu.test) if isinstance(n,ast.Name)}
        self.assertTrue(used <= initialized, used-initialized)
        self.assertIsInstance(menu.test,ast.Compare)
        self.assertIsInstance(menu.test.ops[0],ast.In)
        self.assertEqual(menu.test.left.id,"low")
        self.assertEqual(set(ast.literal_eval(menu.test.comparators[0])),{"меню","главное меню"})
