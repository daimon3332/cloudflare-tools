import json
import shutil
from datetime import datetime
from .config import RULES_FILE
from .models import RulesFile

DEFAULT_RULES = {
    "version": 1,
    "active": "hk-jp-sg-default",
    "rules": [
        {
            "id": "hk-jp-sg-default",
            "name": "港日新默认",
            "regions": ["HKG", "SIN", "TPE", "NRT", "KIX"],
            "quota": {"HKG": "all", "SIN": "all", "TPE": "all", "NRT": "all", "KIX": "all"},
        }
    ],
}

class RuleStore:
    def __init__(self):
        self.rules = self.load()

    def ensure_file(self):
        if not RULES_FILE.exists():
            RULES_FILE.write_text(json.dumps(DEFAULT_RULES, ensure_ascii=False, indent=2), encoding="utf-8")

    def load(self) -> RulesFile:
        self.ensure_file()
        try:
            data = json.loads(RULES_FILE.read_text(encoding="utf-8-sig"))
            return RulesFile.model_validate(data)
        except Exception:
            stamp = datetime.now().strftime("%Y%m%d%H%M%S")
            backup = RULES_FILE.with_name(f"rules.invalid.{stamp}.json")
            if RULES_FILE.exists():
                shutil.copy2(RULES_FILE, backup)
            RULES_FILE.write_text(json.dumps(DEFAULT_RULES, ensure_ascii=False, indent=2), encoding="utf-8")
            return RulesFile.model_validate(DEFAULT_RULES)

    def reload(self) -> RulesFile:
        self.rules = self.load()
        return self.rules

    def save(self, rules: RulesFile) -> RulesFile:
        RULES_FILE.write_text(rules.model_dump_json(indent=2), encoding="utf-8")
        self.rules = rules
        return self.rules

    def active_rule(self, rule_id: str | None = None):
        target = rule_id or self.rules.active
        for rule in self.rules.rules:
            if rule.id == target:
                return rule
        return self.rules.rules[0] if self.rules.rules else None

rule_store = RuleStore()
