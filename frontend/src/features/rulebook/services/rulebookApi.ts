import { getJson, request } from "../../../services/http";
import type { SkillDoc } from "../types";

export const getSkill = () => getJson<SkillDoc>("/skill");

export const getSkillRaw = async () => (await request("/skill/raw")).text();
