import { Refused, find, requireStaff } from "./desk.js";
import { startRental } from "./rentals.js";

export function reserve(data, user, unitId) {
  const unit = find(data.units, unitId);
  if (unit.state === "보유") throw new Refused("지금 바로 빌릴 수 있는 장비입니다");
  if (unit.state === "분실") throw new Refused("예약할 수 없는 장비입니다");
  data.reservations.push({ id: `V${data.reservations.length + 1}`, unit: unitId, user, state: "대기" });
}

/** 빌려줄 수 있게 된 장비를 맨 앞 예약자 몫으로 보관한다. 예약이 없으면 보유로 둔다. */
export function release(data, unit) {
  const next = data.reservations.find((r) => r.unit === unit.id && r.state === "대기");
  unit.state = next ? "보관" : "보유";
  if (next) next.state = "찾아갈 수 있음";
}

export function pickup(data, staff, reservationId) {
  requireStaff(data, staff);
  const reservation = find(data.reservations, reservationId);
  if (reservation.state !== "찾아갈 수 있음") throw new Refused("아직 찾아갈 수 없는 예약입니다");
  reservation.state = "완료";
  startRental(data, reservation.user, find(data.units, reservation.unit));
}
