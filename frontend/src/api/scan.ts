import { api } from './client'

export interface ScanRequest {
  ip_version: 4 | 6
  ports: number[]
  regions: string[]
  rule_id?: string
  scan_count?: number
  workers: number
  latency_limit: number
  speed_test: boolean
  speed_count: number
}

export interface TaskStatus {
  id: string
  state: string
  current: number
  total: number
  available: number
  speed: number
  message: string
}

export interface ScanResult {
  ip: string
  port: number
  latency: number
  iata_code: string
  region: string
  download_speed?: number | null
  test_type: string
  scan_time: string
}

export interface ResultActionRequest {
  scope: 'all' | 'rule' | 'regions'
  rule_id?: string
  regions?: string[]
  limit?: number
  speed_limit?: number
}

export const startScan = async (payload: ScanRequest) => (await api.post<TaskStatus>('/scan/start', payload)).data
export const stopScan = async (id: string) => (await api.post<TaskStatus>(`/scan/${id}/stop`)).data
export const getResults = async (id: string) => (await api.get<ScanResult[]>(`/results/${id}`)).data
export const filterResults = async (id: string, payload: ResultActionRequest) => (await api.post<ScanResult[]>(`/results/${id}/filter`, payload)).data
export const speedTestResults = async (id: string, payload: ResultActionRequest) => (await api.post<ScanResult[]>(`/results/${id}/speedtest`, payload)).data
