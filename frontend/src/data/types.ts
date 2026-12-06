/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  /** 需要在动作里额外提交参数的业务动作，键为动作名，值为输入字段说明。 */
  actionInputs?: Record<string, ActionInput[]>
  /** 第二张统计卡对应的状态，缺省取 statuses[1]。 */
  metricStatus?: string
  /** 第三张统计卡若需按多个状态汇总，在此列出对应状态。 */
  metricGroup?: string[]
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}


export type ActionInput = {
  field: string
  label: string
  placeholder?: string
  required?: boolean
}
