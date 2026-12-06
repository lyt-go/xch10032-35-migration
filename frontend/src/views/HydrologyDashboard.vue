<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>跨模块数据链路仪表板</h2>
        <p class="page-desc">展示六组核心业务链路的数据聚合视图，实时掌握全流域水文情势。</p>
      </div>
      <span v-if="chain" class="refresh-time">数据更新时间 {{ chain?.summary ? '已就绪' : '加载中...' }}</span>
    </header>

    <!-- 六链导航标签 -->
    <nav class="chain-tabs">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        :class="['chain-tab', { active: activeTab === tab.id }]"
        @click="switchTab(tab.id)"
      >
        <span class="tab-icon">{{ tab.icon }}</span>
        <span class="tab-name">{{ tab.name }}</span>
        <span v-if="tab.badge" class="tab-badge">{{ tab.badge }}</span>
      </button>
    </nav>

    <!-- 加载/错误 -->
    <p v-if="status === 'error'" role="alert">跨模块数据暂不可用。<button class="btn" @click="loadData">重试</button></p>
    <p v-else-if="status === 'loading'" role="status">正在聚合全流域跨模块数据…</p>

    <!-- 水情链路 -->
    <div v-if="activeTab === 'hydrology' && status === 'ready'">
      <div class="stat-row">
        <article class="stat-card warning" v-for="m in hydrologyMetrics" :key="m.label">
          <span class="stat-label">{{ m.label }}</span>
          <strong class="stat-value">{{ m.value }}</strong>
        </article>
      </div>
      <h3 class="section-title">测站水情概览</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>测站</th><th>流域</th><th>状态</th><th>水位</th><th>流量</th><th>雨量</th><th>预警</th><th>报汛</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in hydrologyStations" :key="s.station.id">
              <td><strong>{{ s.station['测站名称'] }}</strong></td>
              <td>{{ s.station['所在流域'] }}</td>
              <td><span :class="['badge', statusClass(s.station.status)]">{{ s.station.status }}</span></td>
              <td>
                <template v-if="s.water_level.length">
                  <div v-for="wl in s.water_level" :key="wl.id" class="cell-line">
                    {{ wl['水位值'] }}
                    <span :class="['mini-badge', wl.status === '超警戒' || wl.status === '超保证' ? 'danger' : '']">{{ wl.status }}</span>
                  </div>
                </template>
                <span v-else class="text-muted">--</span>
              </td>
              <td>
                <template v-if="s.flow_rate.length">
                  {{ s.flow_rate[0]['流量值'] || '--' }}
                </template>
                <span v-else class="text-muted">--</span>
              </td>
              <td>
                <div v-for="rf in s.rainfall" :key="rf.id" class="cell-line">
                  {{ rf['日雨量'] }}
                  <span :class="['mini-badge', rf.status === '暴雨' || rf.status === '大雨' ? 'danger' : '']">{{ rf.status }}</span>
                </div>
              </td>
              <td>
                <div v-for="fw in s.flood_warning" :key="fw.id" class="cell-line">
                  <span :class="['mini-badge', fw.status === '已发布' ? 'danger' : '']">{{ fw['预警等级'] || fw.status }}</span>
                </div>
                <span v-if="!s.flood_warning.length" class="text-muted">--</span>
              </td>
              <td>
                <template v-if="s.report_telegram.length">
                  <span :class="['mini-badge', s.report_telegram[0].status === '已收报' ? 'ok' : '']">{{ s.report_telegram[0].status }}</span>
                </template>
                <span v-else class="text-muted">--</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 水质链路 -->
    <div v-if="activeTab === 'water_quality' && status === 'ready'">
      <div class="stat-row">
        <article class="stat-card warning" v-for="m in waterQualityMetrics" :key="m.label">
          <span class="stat-label">{{ m.label }}</span>
          <strong class="stat-value">{{ m.value }}</strong>
        </article>
      </div>
      <h3 class="section-title">采样断面与污染事件</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>断面</th><th>pH值</th><th>溶解氧</th><th>氨氮</th><th>水质状态</th><th>关联污染事件</th></tr>
          </thead>
          <tbody>
            <tr v-for="q in waterQualityItems" :key="q.water_quality.id">
              <td><strong>{{ q.water_quality['采样断面'] }}</strong></td>
              <td>{{ q.water_quality['pH值'] || '--' }}</td>
              <td>{{ q.water_quality['溶解氧'] || '--' }}</td>
              <td>{{ q.water_quality['氨氮'] || '--' }}</td>
              <td><span :class="['badge', q.water_quality.status === '超标' ? 'danger' : 'ok']">{{ q.water_quality.status }}</span></td>
              <td>
                <div v-for="ev in q.pollution_events" :key="ev.id" class="cell-line">
                  {{ ev['污染物'] }} <span :class="['mini-badge', 'warn']">{{ ev.status }}</span>
                </div>
                <span v-if="!q.pollution_events.length" class="text-muted">无关联事件</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 泥沙链路 -->
    <div v-if="activeTab === 'sediment' && status === 'ready'">
      <div class="stat-row">
        <article class="stat-card" v-for="m in sedimentMetrics" :key="m.label">
          <span class="stat-label">{{ m.label }}</span>
          <strong class="stat-value">{{ m.value }}</strong>
        </article>
      </div>
      <h3 class="section-title">泥沙测验与流量关联</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>测站</th><th>含沙量</th><th>输沙率</th><th>颗粒级配</th><th>状态</th><th>关联流量</th><th>流域公报</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in sedimentItems" :key="s.sediment.id">
              <td><strong>{{ s.sediment['关联测站'] }}</strong></td>
              <td>{{ s.sediment['含沙量'] || '--' }}</td>
              <td>{{ s.sediment['输沙率'] || '--' }}</td>
              <td>{{ s.sediment['颗粒级配'] || '--' }}</td>
              <td><span :class="['badge', s.sediment.status === '需复核' ? 'danger' : 'ok']">{{ s.sediment.status }}</span></td>
              <td>
                <div v-for="fr in s.flow_rate" :key="fr.id" class="cell-line">{{ fr['流量值'] || '--' }}</div>
                <span v-if="!s.flow_rate.length" class="text-muted">--</span>
              </td>
              <td>
                <div v-for="wr in s.water_resource" :key="wr.id" class="cell-line">
                  {{ wr['公报年份'] }}
                  <span :class="['mini-badge', 'ok']">{{ wr.status }}</span>
                </div>
                <span v-if="!s.water_resource.length" class="text-muted">--</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 水库链路 -->
    <div v-if="activeTab === 'reservoir' && status === 'ready'">
      <div class="stat-row">
        <article class="stat-card warning" v-for="m in reservoirMetrics" :key="m.label">
          <span class="stat-label">{{ m.label }}</span>
          <strong class="stat-value">{{ m.value }}</strong>
        </article>
      </div>
      <h3 class="section-title">水库运行与下游水位预警</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>水库</th><th>库水位</th><th>入库/出库流量</th><th>运行状态</th><th>关联水位</th><th>关联预警</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in reservoirItems" :key="r.reservoir.id">
              <td><strong>{{ r.reservoir['水库名称'] }}</strong></td>
              <td>{{ r.reservoir['库水位'] }}</td>
              <td>{{ r.reservoir['入库流量'] }} / {{ r.reservoir['出库流量'] }}</td>
              <td><span :class="['badge', r.reservoir.status === '调洪运用' ? 'danger' : 'ok']">{{ r.reservoir.status }}</span></td>
              <td>
                <div v-for="wl in r.water_levels" :key="wl.id" class="cell-line">
                  {{ wl['关联测站'] }}: {{ wl['水位值'] }}
                  <span :class="['mini-badge', wl.status === '超警戒' || wl.status === '超保证' ? 'danger' : '']">{{ wl.status }}</span>
                </div>
                <span v-if="!r.water_levels.length" class="text-muted">--</span>
              </td>
              <td>
                <div v-for="fw in r.flood_warnings" :key="fw.id" class="cell-line">
                  <span :class="['mini-badge', fw.status === '已发布' ? 'danger' : '']">{{ fw['预警等级'] || '--' }}</span>
                </div>
                <span v-if="!r.flood_warnings.length" class="text-muted">--</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 地下水链路 -->
    <div v-if="activeTab === 'groundwater' && status === 'ready'">
      <div class="stat-row">
        <article class="stat-card" v-for="m in groundwaterMetrics" :key="m.label">
          <span class="stat-label">{{ m.label }}</span>
          <strong class="stat-value">{{ m.value }}</strong>
        </article>
      </div>
      <h3 class="section-title">地下水监测与水资源公报</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>监测井号</th><th>地下水埋深</th><th>地下水位</th><th>水温</th><th>状态</th><th>区域</th><th>关联公报</th></tr>
          </thead>
          <tbody>
            <tr v-for="g in groundwaterItems" :key="g.groundwater.id">
              <td><strong>{{ g.groundwater['监测井号'] }}</strong></td>
              <td>{{ g.groundwater['地下水埋深'] || '--' }}</td>
              <td>{{ g.groundwater['地下水水位'] || '--' }}</td>
              <td>{{ g.groundwater['水温'] || '--' }}</td>
              <td>
                <span :class="['badge', g.groundwater.status === '下降显著' || g.groundwater.status === '上升显著' ? 'danger' : 'ok']">
                  {{ g.groundwater.status }}
                </span>
              </td>
              <td>{{ g.region || '--' }}</td>
              <td>
                <div v-for="wr in g.water_resource" :key="wr.id" class="cell-line">
                  {{ wr['公报年份'] }} {{ wr['水资源量'] }}
                </div>
                <span v-if="!g.water_resource.length" class="text-muted">--</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 管理链路 -->
    <div v-if="activeTab === 'management' && status === 'ready'">
      <div class="stat-row">
        <article class="stat-card" v-for="m in managementMetrics" :key="m.label">
          <span class="stat-label">{{ m.label }}</span>
          <strong class="stat-value">{{ m.value }}</strong>
        </article>
      </div>
      <div v-for="mod in managementModules" :key="mod.module" class="mgmt-section">
        <h3 class="section-title">{{ mod.name }}</h3>
        <div class="table-scroll">
          <table class="data-table compact">
            <thead>
              <tr>
                <th>#</th>
                <th v-for="h in mod.headers" :key="h">{{ h }}</th>
                <th>状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in mod.items" :key="item.id">
                <td>{{ item.id }}</td>
                <td v-for="h in mod.fields" :key="h">{{ item[h] || '--' }}</td>
                <td><span :class="['badge', item.status === '不合格' || item.status === '需改进' ? 'danger' : 'ok']">{{ item.status }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { request } from '@/api/client'

// ---- 数据 & 状态 ----
const activeTab = ref('hydrology')
const status = ref<'loading' | 'ready' | 'error'>('loading')

const tabs: { id: string; name: string; icon: string; badge?: string }[] = [
  { id: 'hydrology', name: '水情链路', icon: '🌊' },
  { id: 'water_quality', name: '水质链路', icon: '🔬' },
  { id: 'sediment', name: '泥沙链路', icon: '⛏' },
  { id: 'reservoir', name: '水库链路', icon: '🏗' },
  { id: 'groundwater', name: '地下水链路', icon: '💧' },
  { id: 'management', name: '管理链路', icon: '📋' },
]

// ---- 水情链路 ----
const hydrologyData = ref<any>(null)
const hydrologyStations = computed(() => hydrologyData.value?.stations || [])
const hydrologyMetrics = computed(() => {
  const s = hydrologyData.value?.summary || {}
  return [
    { label: '测站总数', value: s['测站总数'] ?? 0 },
    { label: '超警戒站点', value: s['超警戒站点'] ?? 0 },
    { label: '超保证站点', value: s['超保证站点'] ?? 0 },
    { label: '暴雨站点', value: s['暴雨站点'] ?? 0 },
    { label: '已发布预警', value: s['已发布预警'] ?? 0 },
    { label: '已收报', value: s['已收报'] ?? 0 },
  ]
})

// ---- 水质链路 ----
const waterQualityData = ref<any>(null)
const waterQualityItems = computed(() => waterQualityData.value?.qualities || [])
const waterQualityMetrics = computed(() => {
  const s = waterQualityData.value?.summary || {}
  return [
    { label: '采样总数', value: s['水质采样总数'] ?? 0 },
    { label: '超标站点', value: s['超标站点'] ?? 0 },
    { label: '达标站点', value: s['达标站点'] ?? 0 },
    { label: '污染事件', value: s['污染事件总数'] ?? 0 },
    { label: '处置中', value: s['处置中事件'] ?? 0 },
    { label: '已消除', value: s['已消除事件'] ?? 0 },
  ]
})

// ---- 泥沙链路 ----
const sedimentData = ref<any>(null)
const sedimentItems = computed(() => sedimentData.value?.sediments || [])
const sedimentMetrics = computed(() => {
  const s = sedimentData.value?.summary || {}
  return [
    { label: '测验总数', value: s['泥沙测验总数'] ?? 0 },
    { label: '已分析', value: s['已分析'] ?? 0 },
    { label: '需复核', value: s['需复核'] ?? 0 },
  ]
})

// ---- 水库链路 ----
const reservoirData = ref<any>(null)
const reservoirItems = computed(() => reservoirData.value?.reservoirs || [])
const reservoirMetrics = computed(() => {
  const s = reservoirData.value?.summary || {}
  return [
    { label: '水库总数', value: s['水库总数'] ?? 0 },
    { label: '调洪运用', value: s['调洪运用'] ?? 0 },
    { label: '正常运行', value: s['正常运行'] ?? 0 },
  ]
})

// ---- 地下水链路 ----
const groundwaterData = ref<any>(null)
const groundwaterItems = computed(() => groundwaterData.value?.groundwaters || [])
const groundwaterMetrics = computed(() => {
  const s = groundwaterData.value?.summary || {}
  return [
    { label: '观测总数', value: s['地下水观测总数'] ?? 0 },
    { label: '正常井数', value: s['正常井数'] ?? 0 },
    { label: '下降显著', value: s['下降显著'] ?? 0 },
    { label: '上升显著', value: s['上升显著'] ?? 0 },
    { label: '公报总数', value: s['公报总数'] ?? 0 },
    { label: '已发布公报', value: s['已发布公报'] ?? 0 },
  ]
})

// ---- 管理链路 ----
const managementData = ref<any>(null)
const managementModules = computed(() => {
  const modules = managementData.value?.modules || []
  return modules.map((mod: any) => {
    const item = mod.items[0] || {}
    const allFields = Object.keys(item).filter(k => !['id', 'status'].includes(k))
    return {
      ...mod,
      headers: allFields,
      fields: allFields,
    }
  })
})
const managementMetrics = computed(() => {
  const s = managementData.value?.summary || {}
  return [
    { label: '仪器总数', value: s['仪器总数'] ?? 0 },
    { label: '合格仪器', value: s['合格仪器'] ?? 0 },
    { label: '校准履历', value: s['校准记录数'] ?? 0 },
    { label: '已完成演练', value: s['已完成演练'] ?? 0 },
    { label: '已刊印档案', value: s['已刊印档案'] ?? 0 },
    { label: '已办结服务', value: s['已办结服务'] ?? 0 },
  ]
})

// 兼容旧的 chain 属性
const chain = computed(() => hydrologyData.value)

const statusClass = (s: string): string => {
  if (s === '运行中' || s === '正常') return 'ok'
  if (s === '维修中' || s === '已停用') return 'warn'
  if (s === '待启用') return 'info'
  return ''
}

// ---- 数据加载 ----
const endpoints: Record<string, string> = {
  hydrology: '/api/cross/hydrology',
  water_quality: '/api/cross/water-quality',
  sediment: '/api/cross/sediment',
  reservoir: '/api/cross/reservoir',
  groundwater: '/api/cross/groundwater',
  management: '/api/cross/management',
}

async function loadData() {
  status.value = 'loading'
  try {
    const [hydrology, waterQuality, sediment, reservoir, groundwater, management] =
      await Promise.all([
        request(endpoints.hydrology).then(r => r.json()),
        request(endpoints.water_quality).then(r => r.json()),
        request(endpoints.sediment).then(r => r.json()),
        request(endpoints.reservoir).then(r => r.json()),
        request(endpoints.groundwater).then(r => r.json()),
        request(endpoints.management).then(r => r.json()),
      ])
    hydrologyData.value = hydrology
    waterQualityData.value = waterQuality
    sedimentData.value = sediment
    reservoirData.value = reservoir
    groundwaterData.value = groundwater
    managementData.value = management
    status.value = 'ready'
  } catch {
    status.value = 'error'
  }
}

function switchTab(tabId: string) {
  activeTab.value = tabId
}

onMounted(loadData)
</script>

<style scoped>
.page-desc { color: #666; font-size: 14px; }
.refresh-time { color: #999; font-size: 12px; }

.chain-tabs {
  display: flex; gap: 8px; margin: 20px 0; flex-wrap: wrap;
}
.chain-tab {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 16px; border: 1px solid #d0d0d0; border-radius: 8px;
  background: white; cursor: pointer; font-size: 14px; transition: all .2s;
}
.chain-tab.active {
  background: #1a73e8; color: white; border-color: #1a73e8;
}
.chain-tab:hover:not(.active) { background: #f0f5ff; border-color: #1a73e8; }
.tab-icon { font-size: 18px; }
.tab-badge {
  background: #ea4335; color: white; font-size: 11px; padding: 2px 6px; border-radius: 10px;
  margin-left: 4px;
}

.section-title { margin: 24px 0 12px; font-size: 18px; color: #333; }

.stat-row { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 12px; margin: 16px 0; }
.stat-card { background: white; border: 1px solid #e5e5e5; border-radius: 8px; padding: 16px; text-align: center; }
.stat-card.warning { border-left: 3px solid #f9ab00; }
.stat-label { display: block; font-size: 13px; color: #999; margin-bottom: 6px; }
.stat-value { font-size: 28px; font-weight: 700; color: #222; }

.table-scroll { overflow-x: auto; }
.data-table {
  width: 100%; border-collapse: collapse; font-size: 13px; background: white;
  border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,.06);
}
.data-table th {
  background: #f5f7fa; text-align: left; padding: 10px 12px;
  font-weight: 600; color: #444; border-bottom: 2px solid #e8eaed;
  white-space: nowrap;
}
.data-table td { padding: 10px 12px; border-bottom: 1px solid #f0f0f0; vertical-align: top; }
.data-table tbody tr:hover { background: #fafbfc; }
.data-table.compact td, .data-table.compact th { padding: 6px 10px; font-size: 12px; }

.cell-line { margin-bottom: 4px; }

.badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: 500; }
.badge.ok { background: #e6f4ea; color: #137333; }
.badge.danger { background: #fce8e6; color: #c5221f; }
.badge.warn { background: #fef7e0; color: #b06000; }
.badge.info { background: #e8f0fe; color: #1967d2; }

.mini-badge { display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 11px; }
.mini-badge.ok { background: #e6f4ea; color: #137333; }
.mini-badge.danger { background: #fce8e6; color: #c5221f; }
.mini-badge.warn { background: #fef7e0; color: #b06000; }

.text-muted { color: #bbb; font-size: 12px; }

.mgmt-section { margin-top: 24px; }

.btn { padding: 6px 16px; border: 1px solid #d0d0d0; border-radius: 4px; background: white; cursor: pointer; font-size: 13px; }
.btn:hover { background: #f5f5f5; }
</style>