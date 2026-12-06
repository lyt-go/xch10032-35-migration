<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">水文水资源监测系统</h1>
      <nav class="nav-list">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">水文工程师、测站值守员和数据分析师共同管理水文测站的流量水位监测，记录水质采样数据和洪水预警，核验报汛数据后编制水资源公报。</span>
      </header>
      <RouterView :key="$route.path" />
    </main>
  </div>
</template>

<script setup lang="ts">
const navItems = [{ label: "运营概览", path: "/" }, { label: "数据链路仪表板", path: "/dashboard" }, { label: "测站登记", path: "/station_register" }, { label: "水位监测", path: "/water_level" }, { label: "流量监测", path: "/flow_rate" }, { label: "雨量监测", path: "/rainfall_monitor" }, { label: "水质监测", path: "/water_quality" }, { label: "泥沙测验", path: "/sediment_test" }, { label: "洪水预警", path: "/flood_warning" }, { label: "报汛电报", path: "/report_telegram" }, { label: "设备台账", path: "/instrument_ledger" }, { label: "仪器校准", path: "/instrument_calib" }, { label: "地下水监测", path: "/groundwater_level" }, { label: "水资源公报", path: "/water_resource" }, { label: "水库运行", path: "/reservoir_oper" }, { label: "流域调查", path: "/basin_survey" }, { label: "应急演练", path: "/emergency_drill" }, { label: "资料整编", path: "/hydrology_archive" }, { label: "污染事件", path: "/pollution_event" }, { label: "经费预算", path: "/expend_budget" }, { label: "公众服务", path: "/public_service" }]
</script>
