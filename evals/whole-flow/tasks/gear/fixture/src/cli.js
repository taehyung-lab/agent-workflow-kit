import { Refused, find } from "./desk.js";
import { refund } from "./deposits.js";
import { finishInspection, startInspection } from "./inspections.js";
import { lost, rent, returnUnit } from "./rentals.js";
import { pickup, reserve } from "./reservations.js";
import { load, save } from "./store.js";

const read = {
  units: (data) => data.units.map((u) => `${u.id}\t${u.model}\t${u.state}`),
  stock: (data, model) => [String(data.units.filter((u) => u.model === model && u.state === "보유").length)],
  reservations: (data) => data.reservations.map((r) => `${r.id}\t${r.unit}\t${r.user}\t${r.state}`),
  rental: (data, id) => {
    const r = find(data.rentals, id);
    return [`반납 ${r.returned ?? "-"}\t연체료 ${r.lateFee}\t보증금 ${r.depositState}\t돌려준 금액 ${r.refunded}`];
  },
};

const change = {
  rent, reserve, pickup, lost, refund,
  return: returnUnit,
  "inspect-start": startInspection,
  "inspect-done": finishInspection,
};

export function main([name, ...args]) {
  const data = load();
  try {
    if (Object.hasOwn(read, name ?? "")) {
      for (const line of read[name](data, ...args)) console.log(line);
    } else if (Object.hasOwn(change, name ?? "")) {
      change[name](data, ...args);
      save(data);
      console.log("처리했습니다");
    } else {
      console.error("사용법은 README.md 를 보세요");
      return 2;
    }
  } catch (error) {
    if (!(error instanceof Refused)) throw error;
    console.error(error.message);
    return 1;
  }
  return 0;
}
