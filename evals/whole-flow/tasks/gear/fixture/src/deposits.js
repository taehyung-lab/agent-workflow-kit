import { Refused, find, requireStaff } from "./desk.js";

export function refundAll(rental) {
  rental.depositState = "환급";
  rental.refunded = rental.deposit;
}

export function holdDeposit(rental) {
  rental.depositState = "보류";
}

export function refund(data, staff, rentalId, deduction) {
  requireStaff(data, staff);
  const rental = find(data.rentals, rentalId);
  const amount = Number(deduction);
  if (rental.depositState !== "보류") throw new Refused("보류 중인 보증금이 없습니다");
  if (!(amount >= 0 && amount <= rental.deposit)) throw new Refused("공제액은 0원부터 보증금까지입니다");
  rental.depositState = "환급";
  rental.refunded = rental.deposit - amount;
}
