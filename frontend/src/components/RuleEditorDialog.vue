<template>
  <el-dialog
    :model-value="modelValue"
    fullscreen
    destroy-on-close
    class="rule-dialog"
    @update:model-value="updateDialog"
  >
    <template #header>
      <div class="dialog-header">
        <div>
          <div class="section-title"><span class="badge">Rules</span><span>规则文件编辑</span></div>
          <div class="dialog-subtitle">保存后会同步写入 config/rules.json，后端启动时会自动读取。</div>
        </div>
        <div class="actionbar">
          <el-button @click="emit('reload')">重新读取</el-button>
          <el-button type="primary" @click="save">保存规则</el-button>
        </div>
      </div>
    </template>

    <div class="dialog-body">
      <aside class="rule-list">
        <div class="rule-toolbar">
          <el-button type="primary" @click="addRule">新增</el-button>
          <el-button :disabled="!selectedRule" @click="copyRule">复制</el-button>
          <el-button type="danger" plain :disabled="!selectedRule || local.rules.length <= 1" @click="removeRule">删除</el-button>
        </div>
        <div
          v-for="rule in local.rules"
          :key="rule.id"
          class="rule-item"
          :class="{ active: selectedId === rule.id }"
          @click="selectedId = rule.id"
        >
          <strong>{{ rule.name }}</strong>
          <small>{{ rule.id }}</small>
          <div class="rule-tags">
            <el-tag v-for="code in rule.regions" :key="code" size="small">{{ formatRegion(code) }}</el-tag>
          </div>
        </div>
      </aside>

      <section v-if="selectedRule" class="rule-editor">
        <div class="editor-grid">
          <div>
            <div class="label">规则 ID</div>
            <el-input v-model="selectedRule.id" class="long-control" @change="fixActiveId" />
          </div>
          <div>
            <div class="label">规则名称</div>
            <el-input v-model="selectedRule.name" class="long-control" />
          </div>
          <div>
            <div class="label">当前启用</div>
            <el-switch
              :model-value="local.active === selectedRule.id"
              active-text="启用此规则"
              @change="local.active = selectedRule?.id || local.active"
            />
          </div>
        </div>

        <div class="full-row">
          <div class="label">地区码</div>
          <el-input
            :model-value="selectedRule.regions.join(',')"
            class="long-control"
            placeholder="HKG,SIN,NRT,TPE,KIX"
            @update:model-value="setRegionsValue"
          />
        </div>

        <div class="quota-table">
          <div class="label">地区保留规则</div>
          <div v-for="code in selectedRule.regions" :key="code" class="quota-row">
            <el-tag class="quota-code">{{ formatRegion(code) }}</el-tag>
            <el-select :model-value="quotaMode(code)" class="quota-mode" @change="(value: string | number | boolean) => setQuotaModeValue(code, value)">
              <el-option label="全部保留" value="all" />
              <el-option label="指定数量" value="count" />
            </el-select>
            <el-input-number
              v-if="quotaMode(code) === 'count'"
              :model-value="quotaNumber(code)"
              :min="1"
              :max="100000"
              controls-position="right"
              @update:model-value="(value: number | undefined) => setQuotaCountValue(code, value)"
            />
          </div>
        </div>

        <div class="json-panel">
          <div class="json-title">
            <div class="section-title"><span class="badge">JSON</span><span>高级编辑</span></div>
            <div class="actionbar">
              <el-button @click="syncJson">从表单生成 JSON</el-button>
              <el-button type="warning" plain @click="applyJson">应用 JSON</el-button>
            </div>
          </div>
          <el-input v-model="jsonDraft" type="textarea" resize="none" class="json-preview" :rows="10" spellcheck="false" />
        </div>
      </section>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type { Rule, RulesFile, QuotaValue } from '../api/rules'
import { formatRegion } from '../utils/regions'

const props = defineProps<{ modelValue: boolean; rules: RulesFile }>()
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'update:rules': [value: RulesFile]
  save: [value: RulesFile]
  reload: []
}>()

const emptyRules = (): RulesFile => ({ version: 1, active: '', rules: [] })
const clone = <T,>(value: T): T => JSON.parse(JSON.stringify(value))
const local = ref<RulesFile>(emptyRules())
const selectedId = ref('')
const jsonDraft = ref('')
const selectedRule = computed(() => local.value.rules.find(rule => rule.id === selectedId.value))

watch(
  () => props.modelValue,
  value => {
    if (!value) return
    local.value = clone(props.rules)
    if (!local.value.rules.length) addRule()
    selectedId.value = local.value.active || local.value.rules[0]?.id || ''
    syncJson()
  },
)

function normalizedRegions(text: string) {
  return text.split(/[,，;；\s]+/).map(item => item.trim().toUpperCase()).filter(Boolean)
}

function updateDialog(value: boolean) {
  emit('update:modelValue', value)
}

function uniqueId(prefix = 'rule') {
  const base = `${prefix}-${Date.now().toString(36)}`
  let id = base
  let index = 1
  while (local.value.rules.some(rule => rule.id === id)) id = `${base}-${index++}`
  return id
}

function normalizeRule(rule: Rule) {
  rule.id = rule.id.trim() || uniqueId()
  rule.name = rule.name.trim() || rule.id
  rule.regions = [...new Set(rule.regions.map(item => item.trim().toUpperCase()).filter(Boolean))]
  const nextQuota: Record<string, QuotaValue> = {}
  for (const code of rule.regions) nextQuota[code] = rule.quota[code] ?? 'all'
  rule.quota = nextQuota
}

function addRule() {
  const id = uniqueId('custom')
  const rule: Rule = { id, name: '自定义规则', regions: ['HKG', 'SIN', 'TPE', 'NRT', 'KIX'], quota: { HKG: 'all', SIN: 'all', TPE: 'all', NRT: 'all', KIX: 'all' } }
  local.value.rules.push(rule)
  local.value.active = id
  selectedId.value = id
  syncJson()
}

function copyRule() {
  if (!selectedRule.value) return
  const rule = clone(selectedRule.value)
  rule.id = uniqueId(selectedRule.value.id)
  rule.name = `${selectedRule.value.name} 副本`
  local.value.rules.push(rule)
  selectedId.value = rule.id
  syncJson()
}

function removeRule() {
  const index = local.value.rules.findIndex(rule => rule.id === selectedId.value)
  if (index < 0 || local.value.rules.length <= 1) return
  local.value.rules.splice(index, 1)
  selectedId.value = local.value.rules[Math.max(0, index - 1)].id
  if (!local.value.rules.some(rule => rule.id === local.value.active)) local.value.active = selectedId.value
  syncJson()
}

function fixActiveId() {
  if (!selectedRule.value) return
  normalizeRule(selectedRule.value)
  selectedId.value = selectedRule.value.id
  if (!local.value.active) local.value.active = selectedRule.value.id
  syncJson()
}

function setRegions(text: string) {
  if (!selectedRule.value) return
  selectedRule.value.regions = normalizedRegions(text)
  normalizeRule(selectedRule.value)
  syncJson()
}

function setRegionsValue(value: string | number) {
  setRegions(String(value))
}

function quotaMode(code: string) {
  return selectedRule.value?.quota[code] === 'all' ? 'all' : 'count'
}

function quotaNumber(code: string) {
  const value = selectedRule.value?.quota[code]
  return typeof value === 'number' ? value : 1
}

function setQuotaMode(code: string, mode: string) {
  if (!selectedRule.value) return
  selectedRule.value.quota[code] = mode === 'all' ? 'all' : quotaNumber(code)
  syncJson()
}

function setQuotaModeValue(code: string, value: string | number | boolean) {
  setQuotaMode(code, String(value))
}

function setQuotaCount(code: string, value: number) {
  if (!selectedRule.value) return
  selectedRule.value.quota[code] = Math.max(1, Math.floor(value || 1))
  syncJson()
}

function setQuotaCountValue(code: string, value: number | undefined) {
  setQuotaCount(code, Number(value || 1))
}

function syncJson() {
  jsonDraft.value = JSON.stringify(local.value, null, 2)
}

function applyJson() {
  try {
    const parsed = JSON.parse(jsonDraft.value) as RulesFile
    if (!Array.isArray(parsed.rules)) throw new Error('rules must be an array')
    parsed.version = Number(parsed.version || 1)
    parsed.rules.forEach(normalizeRule)
    parsed.active = parsed.rules.some(rule => rule.id === parsed.active) ? parsed.active : parsed.rules[0]?.id || ''
    local.value = parsed
    selectedId.value = parsed.active
    syncJson()
    ElMessage.success('JSON 已应用到表单')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : 'JSON 格式错误')
  }
}

function save() {
  local.value.rules.forEach(normalizeRule)
  if (!local.value.rules.length) return ElMessage.error('至少需要一条规则')
  if (!local.value.rules.some(rule => rule.id === local.value.active)) local.value.active = local.value.rules[0].id
  const payload = clone(local.value)
  emit('update:rules', payload)
  emit('save', payload)
}
</script>
