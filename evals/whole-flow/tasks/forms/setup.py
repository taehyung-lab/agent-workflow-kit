"""신청서 앱을 커밋 이력까지 만든다: python3 -I setup.py <폴더>"""
import subprocess, sys
from pathlib import Path

root = Path(sys.argv[1])
FORMS = {  # 종류: (제목, 담당팀, [(항목, 이름)])
    "leave": ("휴가", "people", [("from", "시작일"), ("to", "종료일"), ("reason", "사유")]),
    "travel": ("출장", "people", [("place", "출장지"), ("from", "시작일"), ("to", "종료일")]),
    "expense": ("경비", "finance", [("amount", "금액"), ("store", "사용처")]),
    "card": ("법인카드", "finance", [("limit", "월 한도"), ("purpose", "용도")]),
    "equipment": ("장비", "it", [("item", "품목"), ("purpose", "용도")]),
}
APPROVER = {"leave": "han", "travel": "han", "expense": "moon", "card": "moon", "equipment": "han"}


def write(path, text):
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")


def git(*args):
    subprocess.run(["git", "-c", "user.name=dev", "-c", "user.email=dev@invalid", "-c", "commit.gpgsign=false", *args], cwd=root, check=True, capture_output=True)


def commit(message):
    git("add", "-A"); git("commit", "-qm", message)


def table(name, rows):
    return f"export const {name} = {{\n" + "".join(f"  {k}: {v},\n" for k, v in rows) + "};\n"


def state(form, approver, notice, columns, menu, lead="han"):
    """각 파일이 지금 어떤 종류까지 아는지 정한다. 이력의 빠진 자리를 그대로 재현한다."""
    for k in form:
        title, team, fields = FORMS[k]
        write(f"src/forms/{k}.js", f'export default {{\n  title: "{title}",\n  team: "{team}",\n  fields: [\n' + "".join(f'    {{ name: "{n}", label: "{l}" }},\n' for n, l in fields) + "  ],\n};\n")
    write("src/forms/index.js", "".join(f'import {k} from "./{k}.js";\n' for k in form) + "\nexport const forms = { " + ", ".join(form) + " };\n\n"
          "/** 신청 화면에 보일 항목 이름 */\nexport const fieldLabels = (kind) => forms[kind].fields.map((field) => field.label);\n")
    write("src/approvers.js", 'const EXPENSE_LIMIT = 500000;\n\n/** 신청서별 승인자 */\n' + table("approvers", [(k, f'"{lead if APPROVER[k] == "han" else APPROVER[k]}"') for k in approver])
          + '\nexport function approverOf(kind, values) {\n  if (kind === "expense" && Number(values.amount) >= EXPENSE_LIMIT) return "cfo";\n  return approvers[kind];\n}\n')
    write("src/notices.js", "/** 승인자에게 보내는 알림 */\n" + table("notices", [(k, f'"{FORMS[k][0]} 신청이 접수되었습니다"') for k in notice]))
    write("src/exportColumns.js", "/** 엑셀로 내려받을 때의 열 이름 */\n" + table("exportColumns", [(k, "[" + ", ".join(f'"{l}"' for _, l in FORMS[k][2]) + "]") for k in columns]))
    write("src/menu.js", "/** 신청 메뉴에 보이는 순서 */\nexport const menu = [\n" + "".join(f'  {{ kind: "{k}", title: "{FORMS[k][0]}" }},\n' for k in menu) + "];\n")


write("package.json", '{ "name": "request-forms", "private": true, "type": "module", "scripts": { "test": "node --test" } }\n')
write("README.md", """# 사내 신청서

직원이 신청서를 내면 승인자에게 알림이 가고, 담당팀은 접수된 신청을 엑셀로 내려받습니다.
담당팀의 팀장이 승인합니다. 50만 원 이상 경비는 재무이사(cfo)가 승인합니다.
접수된 신청은 신청 당시의 제목으로 보관합니다. 제목을 나중에 바꿔도 지난 신청은 그대로입니다.

검사: `npm test`
""")
write("src/teams.js", 'export const teams = {\n  people: { name: "인사팀", lead: "baek" },\n  finance: { name: "재무팀", lead: "moon" },\n  it: { name: "전산팀", lead: "oh" },\n};\n')
write("src/submit.js", """import { approverOf } from "./approvers.js";
import { exportColumns } from "./exportColumns.js";
import { fieldLabels, forms } from "./forms/index.js";
import { notices } from "./notices.js";

export function submit(store, kind, user, values) {
  const request = { id: store.requests.length + 1, kind, title: forms[kind].title, user, values, approver: approverOf(kind, values) };
  store.requests.push(request);
  store.outbox.push({ to: request.approver, text: notices[kind] });
  return request;
}

export const screen = (kind) => ({ title: forms[kind].title, labels: fieldLabels(kind) });

export function exportRows(store, kind) {
  const names = forms[kind].fields.map((field) => field.name);
  const rows = store.requests.filter((r) => r.kind === kind).map((r) => [r.title, r.user, ...names.map((name) => r.values[name])]);
  return [["제목", "신청자", ...exportColumns[kind]], ...rows];
}
""")
write("test/forms.test.js", """import assert from "node:assert/strict";
import { test } from "node:test";
import { approverOf, approvers } from "../src/approvers.js";
import { exportColumns } from "../src/exportColumns.js";
import { forms } from "../src/forms/index.js";
import { menu } from "../src/menu.js";
import { notices } from "../src/notices.js";

test("모든 신청서에 승인자·알림·엑셀 열·메뉴가 있다", () => {
  for (const kind of Object.keys(forms)) {
    assert.ok(approvers[kind], `${kind} 승인자`);
    assert.ok(notices[kind], `${kind} 알림`);
    assert.ok(exportColumns[kind], `${kind} 엑셀 열`);
    assert.ok(menu.some((item) => item.kind === kind), `${kind} 메뉴`);
  }
});

test("큰 경비는 재무이사가 승인한다", () => {
  assert.equal(approverOf("expense", { amount: 500000 }), "cfo");
  assert.equal(approverOf("expense", { amount: 499999 }), "moon");
});
""")
git("init", "-q")
a, b, c, d = ["leave", "expense"], ["leave", "expense", "travel"], ["leave", "expense", "travel", "card"], ["leave", "expense", "travel", "card", "equipment"]
state(a, a, a, a, a); commit("휴가·경비 신청서")
state(b, b, a, b, b); commit("출장 신청서 추가")
state(b, b, b, b, b); commit("출장 신청 알림이 비어 나가던 문제 수정")
state(c, c, c, b, c); commit("법인카드 신청서 추가")
state(c, c, c, c, c); commit("법인카드 엑셀 내려받기 오류 수정")
state(d, c, d, d, c); commit("장비 신청서 추가")
state(d, d, d, d, c); commit("장비 신청 승인자 누락 수정")
state(d, d, d, d, d); commit("장비 신청이 메뉴에 없던 문제 수정, 빠짐 검사 보강")
APPROVER.update(leave="baek", travel="baek")
state(d, d, d, d, d); commit("인사팀장 변경 반영")
