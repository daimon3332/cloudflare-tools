import { api } from './client'

export type QuotaValue = number | 'all'
export interface Rule { id: string; name: string; regions: string[]; quota: Record<string, QuotaValue> }
export interface RulesFile { version: number; active: string; rules: Rule[] }

export const getRules = async () => (await api.get<RulesFile>('/rules')).data
export const saveRules = async (rules: RulesFile) => (await api.put<RulesFile>('/rules', rules)).data
export const reloadRules = async () => (await api.post<RulesFile>('/rules/reload')).data
