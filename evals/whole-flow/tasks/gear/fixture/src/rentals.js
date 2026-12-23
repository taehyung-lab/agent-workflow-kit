import { Refused, find, requireStaff } from "./desk.js";
import { holdDeposit, refundAll } from "./deposits.js";
import { release } from "./reservations.js";

const DAY = 24 * 60 * 60 * 1000;
const LATE_FEE_PER_DAY = 1000;

export function startRental(data, user, unit) {
  const due = new Date(Date.parse(data.today) + 7 * DAY).toISOString().slice(0, 10);
  unit.state = "대여중";
  data.rentals.push({ id: `R${data.rentals.length + 1}`, unit: unit.id, user, due, returned: null, lateFee: 0, deposit: 50000, depositState: "맡음", refunded: 0 });
}

export function rent(data, staff, user, unitId) {
  requireStaff(data, staff);
  const unit = find(data.units, unitId);
  if (unit.state !== "보유") throw new Refused("지금 빌려줄 수 없는 장비입니다");
  startRental(data, user, unit);
}

function openRental(data, rentalId) {
  const rental = find(data.rentals, rentalId);
  if (rental.returned) throw new Refused("이미 끝난 대여입니다");
  return rental;
}

export function returnUnit(data, staff, rentalId) {
  requireStaff(data, staff);
  const rental = openRental(data, rentalId);
  rental.returned = data.today;
  rental.lateFee = Math.max(0, Date.parse(data.today) - Date.parse(rental.due)) / DAY * LATE_FEE_PER_DAY;
  refundAll(rental);
  release(data, find(data.units, rental.unit));
}

export function lost(data, staff, rentalId) {
  requireStaff(data, staff);
  const rental = openRental(data, rentalId);
  rental.returned = data.today;
  holdDeposit(rental);
  find(data.units, rental.unit).state = "분실";
  for (const r of data.reservations) if (r.unit === rental.unit && r.state === "대기") r.state = "취소";
}
