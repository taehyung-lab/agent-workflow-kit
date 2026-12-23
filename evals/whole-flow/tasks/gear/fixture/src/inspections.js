import { Refused, find, requireStaff } from "./desk.js";
import { release } from "./reservations.js";

export function startInspection(data, staff, unitId) {
  requireStaff(data, staff);
  const unit = find(data.units, unitId);
  if (unit.state !== "보유") throw new Refused("창구에 있는 장비만 점검할 수 있습니다");
  unit.state = "점검중";
}

export function finishInspection(data, staff, unitId) {
  requireStaff(data, staff);
  const unit = find(data.units, unitId);
  if (unit.state !== "점검중") throw new Refused("점검 중인 장비가 아닙니다");
  release(data, unit);
}
