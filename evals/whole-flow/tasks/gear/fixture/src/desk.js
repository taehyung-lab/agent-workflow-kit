export class Refused extends Error {}

export function requireStaff(data, user) {
  if (!data.staff.includes(user)) throw new Refused("창구 직원만 처리할 수 있습니다");
}

export function find(list, id) {
  const found = list.find((item) => item.id === id);
  if (!found) throw new Refused(`찾을 수 없습니다: ${id}`);
  return found;
}
