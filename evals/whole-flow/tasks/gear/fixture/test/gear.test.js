import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { refund } from "../src/deposits.js";
import { finishInspection } from "../src/inspections.js";
import { lost, returnUnit } from "../src/rentals.js";

const sample = () => JSON.parse(readFileSync(new URL("./sample.json", import.meta.url), "utf8"));
const unit = (data, id) => data.units.find((u) => u.id === id);

test("반납하면 연체료를 매기고 보증금을 돌려주고 다음 예약자 몫으로 보관한다", () => {
  const data = sample();
  returnUnit(data, "seo", "R1");
  assert.equal(data.rentals[0].lateFee, 2000);
  assert.equal(data.rentals[0].refunded, 50000);
  assert.equal(unit(data, "cam-1").state, "보관");
  assert.equal(data.reservations[1].state, "찾아갈 수 있음");
});

test("분실하면 보증금을 보류했다가 공제하고 돌려준다", () => {
  const data = sample();
  lost(data, "seo", "R1");
  assert.equal(data.rentals[0].depositState, "보류");
  refund(data, "seo", "R1", "30000");
  assert.equal(data.rentals[0].refunded, 20000);
});

test("점검이 끝나면 다시 빌려줄 수 있다", () => {
  const data = sample();
  finishInspection(data, "seo", "mic-2");
  assert.equal(unit(data, "mic-2").state, "보유");
});

test("직원이 아니면 반납을 처리할 수 없다", () => {
  assert.throws(() => returnUnit(sample(), "min", "R1"), /창구 직원/);
});
