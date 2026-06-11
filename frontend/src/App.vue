<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand"><div class="logo">CF</div><span>Cloudflare 优选 IP</span></div>
      <el-tag :type="status.state === 'running' ? 'success' : 'info'">{{ status.state || 'ready' }}</el-tag>
    </header>

    <main class="page">
      <section class="card">
        <div class="card-header">
          <div class="section-title"><span class="badge">01</span><span>延迟扫描配置</span></div>
          <div class="actionbar">
            <el-button type="primary" :loading="running" @click="start(4)">IPv4 延迟扫描</el-button>
            <el-button type="success" :loading="running" @click="start(6)">IPv6 延迟扫描</el-button>
            <el-button type="danger" :disabled="!taskId || !running" @click="stop">停止</el-button>
            <el-button :disabled="!taskId" @click="downloadCsv">导出 CSV</el-button>
            <el-button :disabled="!taskId" @click="downloadIps">导出 IP TXT</el-button>
            <el-button @click="clearLocal">清空结果</el-button>
          </div>
        </div>
        <div class="card-body">
          <div class="grid-4">
            <div><div class="label">IP 版本</div><el-select v-model="form.ip_version" class="long-control"><el-option label="IPv4" :value="4"/><el-option label="IPv6" :value="6"/></el-select></div>
            <div><div class="label">扫描数量（所有端口总数）</div><el-input-number v-model="form.scan_count" :min="1" :max="200000" controls-position="right" class="long-control"/></div>
            <div><div class="label">并发线程</div><el-input-number v-model="form.workers" :min="1" :max="1000" controls-position="right" class="long-control"/></div>
            <div><div class="label">延迟上限(ms，第一轮过滤)</div><el-input-number v-model="form.latency_limit" :min="1" :max="10000" controls-position="right" class="long-control"/></div>
          </div>

          <div class="full-row">
            <div class="label">地区码（第一轮扫描过滤，可为空）</div>
            <el-input v-model="regionsText" class="long-control" placeholder="HKG,SIN,TPE,NRT,KIX" />
          </div>

          <div class="full-row">
            <div class="label">端口列表（至少选择 1 个，默认 443）</div>
            <el-checkbox-group v-model="form.ports" class="port-checkboxes">
              <el-checkbox-button v-for="port in defaultPorts" :key="port" :value="port">{{ port }}</el-checkbox-button>
            </el-checkbox-group>
          </div>

          <div class="full-row">
            <div class="label">当前规则</div>
            <div class="actionbar">
              <el-select v-model="rules.active" style="min-width: 360px" @change="syncRuleToForm">
                <el-option v-for="rule in rules.rules" :key="rule.id" :label="rule.name" :value="rule.id" />
              </el-select>
              <el-button type="primary" plain @click="ruleDialog = true">编辑规则</el-button>
              <el-button @click="loadRules">重新读取规则文件</el-button>
            </div>
            <div v-if="activeRule" class="rule-summary">
              <div><b>{{ activeRule.name }}</b><span>{{ activeRule.id }}</span></div>
              <div>地区：{{ activeRule.regions.map(code => formatRegion(code)).join(' / ') }}</div>
              <div>保留：{{ activeRuleQuotaText }}</div>
            </div>
          </div>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div class="section-title"><span class="badge">02</span><span>筛选 / 下载测速</span></div>
          <div class="actionbar">
            <el-button :disabled="!canUseResults" @click="filterAll">恢复全部结果</el-button>
            <el-button type="primary" plain :disabled="!canUseResults" @click="filterByRule">应用当前规则</el-button>
            <el-button :disabled="!canUseResults" @click="filterByRegions">只看指定地区</el-button>
            <el-button type="success" :loading="speedTesting" :disabled="!canUseResults" @click="speedTest('all')">全量测速</el-button>
            <el-button type="success" plain :loading="speedTesting" :disabled="!canUseResults" @click="speedTest('rule')">当前规则测速</el-button>
            <el-button type="warning" plain :loading="speedTesting" :disabled="!canUseResults" @click="speedTest('regions')">指定地区测速</el-button>
          </div>
        </div>
        <div class="card-body">
          <div class="grid-3">
            <div>
              <div class="label">指定地区</div>
              <el-input v-model="actionRegionsText" class="long-control" placeholder="HKG,SIN,TPE,NRT,KIX" />
            </div>
            <div>
              <div class="label">测速前 N 个（0 表示全部；不影响当前规则测速）</div>
              <el-input-number v-model="speedLimit" :min="0" :max="100000" controls-position="right" class="long-control"/>
            </div>
            <div>
              <div class="label">下载速度下限(MB/s)</div>
              <el-input-number v-model="speedFloor" :min="0" :max="100000" :precision="2" controls-position="right" class="long-control"/>
            </div>
          </div>
        </div>
      </section>

      <section class="stats">
        <div class="stat"><div class="name">总进度</div><div class="value">{{ status.current }}/{{ status.total }}</div></div>
        <div class="stat"><div class="name">可用数量</div><div class="value">{{ status.available }}</div></div>
        <div class="stat"><div class="name">速度</div><div class="value">{{ status.speed }}/s</div></div>
        <div class="stat"><div class="name">地区数</div><div class="value">{{ regionCount }}</div></div>
        <div class="stat"><div class="name">端口</div><div class="value">{{ form.ports.join(',') }}</div></div>
        <div class="stat"><div class="name">结果</div><div class="value">{{ results.length }}</div></div>
      </section>

      <section v-if="regionStats.length" class="card">
        <div class="card-header"><div class="section-title"><span class="badge">03</span><span>地区统计</span></div></div>
        <div class="region-stats">
          <el-tag v-for="item in regionStats" :key="item.code" size="large">{{ formatRegion(item.code, item.region) }}：{{ item.count }}</el-tag>
        </div>
      </section>

      <section class="workspace">
        <div class="card log-card">
          <div class="card-header"><div class="section-title"><span class="badge">04</span><span>实时日志</span></div></div>
          <div class="log-box"><div v-for="(line, index) in logs" :key="index">{{ line }}</div></div>
        </div>

        <div class="card table-card">
          <div class="card-header"><div class="section-title"><span class="badge">05</span><span>扫描结果</span></div></div>
          <el-table :data="results" height="520" style="width: 100%" stripe>
            <el-table-column type="index" width="70" label="#" />
            <el-table-column prop="ip" label="IP" min-width="180" />
            <el-table-column prop="port" label="端口" width="90" />
            <el-table-column label="地区码" width="190">
              <template #default="scope">{{ formatRegion(scope.row.iata_code, scope.row.region) }}</template>
            </el-table-column>
            <el-table-column prop="region" label="地区" width="120" />
            <el-table-column prop="latency" label="延迟(ms)" sortable width="130" />
            <el-table-column prop="download_speed" label="下载速度(MB/s)" sortable width="160" />
            <el-table-column label="操作" width="120">
              <template #default="scope"><el-button size="small" @click="copy(scope.row.ip + ':' + scope.row.port)">复制</el-button></template>
            </el-table-column>
          </el-table>
        </div>
      </section>
    </main>

    <RuleEditorDialog v-model="ruleDialog" :rules="rules" @update:rules="applyRulesDraft" @save="saveRuleFile" @reload="loadRules" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import RuleEditorDialog from './components/RuleEditorDialog.vue'
import { getRules, reloadRules, saveRules, type RulesFile } from './api/rules'
import { filterResults, getResults, speedTestResults, startScan, stopScan, type ResultActionRequest, type ScanRequest, type ScanResult, type TaskStatus } from './api/scan'
import { formatRegion } from './utils/regions'

const defaultPorts = [443, 2053, 2083, 2087, 2096, 8443]
const defaultRules: RulesFile = { version: 1, active: '', rules: [] }
const rules = reactive<RulesFile>(defaultRules)
const ruleDialog = ref(false)
const taskId = ref('')
const results = ref<ScanResult[]>([])
const logs = ref<string[]>(['等待开始扫描'])
const speedTesting = ref(false)
const status = reactive<TaskStatus>({ id: '', state: 'ready', current: 0, total: 0, available: 0, speed: 0, message: '' })
const regionsText = ref('HKG,SIN,TPE,NRT,KIX')
const actionRegionsText = ref('HKG,SIN,TPE,NRT,KIX')
const speedLimit = ref(0)
const speedFloor = ref(0)
const form = reactive<ScanRequest>({ ip_version: 4, ports: [443], regions: ['HKG', 'SIN', 'TPE', 'NRT', 'KIX'], scan_count: 6000, workers: 200, latency_limit: 220, speed_test: false, speed_count: 10 })
const running = computed(() => status.state === 'running')
const canUseResults = computed(() => Boolean(taskId.value) && !['running', 'stopping'].includes(status.state))
const activeRule = computed(() => rules.rules.find(item => item.id === rules.active))
const regionCount = computed(() => new Set(results.value.map(item => item.iata_code)).size)
const activeRuleQuotaText = computed(() => {
  if (!activeRule.value) return '未选择'
  return activeRule.value.regions.map(code => `${formatRegion(code)}:${activeRule.value?.quota[code] ?? 'all'}`).join(' / ')
})
const regionStats = computed(() => {
  const counts = new Map<string, { count: number; region: string }>()
  for (const result of results.value) {
    const current = counts.get(result.iata_code)
    counts.set(result.iata_code, { count: (current?.count || 0) + 1, region: result.region })
  }
  return [...counts.entries()].sort((a, b) => b[1].count - a[1].count).map(([code, value]) => ({ code, ...value }))
})

function parseCsv(text: string) { return text.split(/[,，;；\s]+/).map(item => item.trim().toUpperCase()).filter(Boolean) }
function syncRuleToForm() { if (activeRule.value) { regionsText.value = activeRule.value.regions.join(','); actionRegionsText.value = regionsText.value } }
async function loadRules() {
  const data = await reloadRules()
  Object.assign(rules, data)
  syncRuleToForm()
  ElMessage.success('已读取规则文件')
}
function applyRulesDraft(data: RulesFile) {
  Object.assign(rules, data)
}
async function saveRuleFile(draft?: RulesFile) {
  const data = await saveRules(JSON.parse(JSON.stringify(draft || rules)))
  Object.assign(rules, data)
  ruleDialog.value = false
  ElMessage.success('规则已保存到 config/rules.json')
}
async function start(version: 4 | 6) {
  form.ip_version = version
  form.regions = parseCsv(regionsText.value)
  if (!form.ports.length) return ElMessage.error('请至少选择 1 个端口')
  logs.value = ['任务启动中...']
  results.value = []
  const task = await startScan({ ...form, speed_test: false, rule_id: rules.active })
  Object.assign(status, task)
  taskId.value = task.id
  openSocket(task.id)
}
function openSocket(id: string) {
  const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/scan/${id}`)
  ws.onmessage = async event => {
    const data = JSON.parse(event.data)
    if (data.type === 'progress') Object.assign(status, data, { state: 'running' })
    if (data.message) logs.value.push(data.message)
    if (data.type === 'done') {
      status.state = data.state
      results.value = await getResults(id)
    }
  }
}
function actionPayload(scope: ResultActionRequest['scope']): ResultActionRequest {
  const payload: ResultActionRequest = { scope, rule_id: rules.active }
  if (scope === 'regions') payload.regions = parseCsv(actionRegionsText.value)
  if (scope !== 'rule' && speedLimit.value > 0) payload.limit = speedLimit.value
  if (speedFloor.value > 0) payload.speed_limit = speedFloor.value
  return payload
}
async function filterAll() {
  if (!taskId.value) return
  results.value = await filterResults(taskId.value, { scope: 'all' })
  ElMessage.success('已恢复全部扫描结果')
}
async function filterByRule() {
  if (!taskId.value) return
  results.value = await filterResults(taskId.value, actionPayload('rule'))
  ElMessage.success('已应用当前规则')
}
async function filterByRegions() {
  if (!taskId.value) return
  const regions = parseCsv(actionRegionsText.value)
  if (!regions.length) return ElMessage.error('请填写指定地区')
  results.value = await filterResults(taskId.value, { scope: 'regions', regions })
  ElMessage.success('已按地区筛选')
}
async function speedTest(scope: ResultActionRequest['scope']) {
  if (!taskId.value) return
  if (scope === 'regions' && !parseCsv(actionRegionsText.value).length) return ElMessage.error('请填写指定地区')
  speedTesting.value = true
  try {
    results.value = await speedTestResults(taskId.value, actionPayload(scope))
    ElMessage.success('下载测速完成')
  } finally {
    speedTesting.value = false
  }
}
async function stop() { if (taskId.value) Object.assign(status, await stopScan(taskId.value)) }
function clearLocal() { results.value = []; logs.value = ['已清空本地结果'] }
function copy(text: string) { navigator.clipboard.writeText(text); ElMessage.success(`已复制 ${text}`) }
function downloadCsv() { if (taskId.value) location.href = `/api/export/${taskId.value}` }
function downloadIps() { if (taskId.value) location.href = `/api/export/${taskId.value}/ips` }

onMounted(async () => {
  Object.assign(rules, await getRules())
  syncRuleToForm()
})
</script>
