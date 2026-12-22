<template>
  <div class="page-shell">
    <div class="page-header">
      <div>
        <h1 class="page-title">数据与计划</h1>
      </div>
      <div class="toolbar-actions">
        <el-popover placement="bottom-end" :width="260" trigger="click">
          <template #reference>
            <el-button>
              <el-icon><Download /></el-icon>
              <span>模板下载</span>
            </el-button>
          </template>
          <div class="tpl-popover">
            <div class="tpl-format-row">
              <span class="tpl-label">文件格式</span>
              <el-radio-group v-model="templateFormat" size="small">
                <el-radio-button value="xlsx" :disabled="appStore.mockMode">.xlsx</el-radio-button>
                <el-radio-button value="csv">.csv</el-radio-button>
              </el-radio-group>
            </div>
            <div class="tpl-list">
              <el-button
                v-for="item in TEMPLATE_ENTITIES"
                :key="item.value"
                text
                class="tpl-item-btn"
                @click="handleDownloadTemplate(item.value)"
              >
                {{ item.label }}
              </el-button>
            </div>
          </div>
        </el-popover>

        <el-button @click="openImportDialog">
          <el-icon><Upload /></el-icon>
          <span>批量导入</span>
        </el-button>

        <el-button @click="genVisible = true">
          <el-icon><MagicStick /></el-icon>
          <span>生成虚构数据</span>
        </el-button>

        <el-button type="primary" @click="openCreate">
          <el-icon><Plus /></el-icon>
          <span>新增{{ currentTabLabel }}</span>
        </el-button>
        <el-button plain type="primary" @click="$router.push('/run')">去模拟投档 →</el-button>
      </div>
    </div>

    <el-alert
      v-if="loadError"
      type="error"
      :title="loadError"
      show-icon
      closable
      @close="loadError = ''"
    >
      <template #default>
        <el-button link type="danger" @click="refreshAll">重试</el-button>
      </template>
    </el-alert>

    <section class="surface-card">
      <div class="tab-toolbar">
        <el-tabs v-model="activeTab" class="entity-tabs" @tab-change="handleTabChange">
          <el-tab-pane label="高中" name="high_schools" />
          <el-tab-pane label="初中" name="junior_schools" />
          <el-tab-pane label="考生" name="candidates" />
          <el-tab-pane label="招生计划与名额分配" name="plans" />
          <el-tab-pane label="自主招生资格" name="qualifications" />
          <el-tab-pane label="志愿" name="volunteers" />
        </el-tabs>

        <div class="filter-bar">
          <el-button v-if="activeTab === 'plans'" @click="openBatchLineDialog">
            批量设置控制线
          </el-button>
          <el-input
            v-model="keyword"
            placeholder="输入关键字筛选"
            clearable
            style="width: 220px"
            @keyup.enter="handleSearch"
            @clear="handleSearch"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
          </el-input>
          <el-button :loading="loading" @click="refreshAll">
            <el-icon><Refresh /></el-icon>
            <span>刷新</span>
          </el-button>
        </div>
      </div>

      <div class="table-wrap" role="region" :aria-label="`${currentTabLabel}数据表`" tabindex="0">
        <el-table v-loading="loading" :data="rows" border stripe empty-text="暂无数据，可点击上方新增或生成虚构数据">
          <template v-if="activeTab === 'high_schools'">
            <el-table-column prop="code" label="学校编号" width="110" class-name="mono" />
            <el-table-column prop="name" label="高中名称" min-width="200" />
            <el-table-column label="统招接收批次" width="140">
              <template #default="{ row }">
                <el-tag size="small" :type="row.unified_batch === 3 ? 'primary' : 'info'">
                  第 {{ row.unified_batch }} 批
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="自主招生资格" width="130">
              <template #default="{ row }">
                <el-tag size="small" :type="row.self_recruit_flag ? 'success' : 'info'">
                  {{ row.self_recruit_flag ? '有自招' : '无' }}
                </el-tag>
              </template>
            </el-table-column>
          </template>

          <template v-else-if="activeTab === 'junior_schools'">
            <el-table-column prop="code" label="初中编号" width="120" class-name="mono" />
            <el-table-column prop="name" label="初中名称" min-width="240" />
            <el-table-column label="类型" width="120">
              <template #default><el-tag size="small" type="info">生源初中</el-tag></template>
            </el-table-column>
          </template>

          <template v-else-if="activeTab === 'candidates'">
            <el-table-column prop="exam_no" label="考生号" width="130" class-name="mono" />
            <el-table-column prop="name" label="虚构姓名" min-width="150" />
            <el-table-column label="所属初中" min-width="180">
              <template #default="{ row }">{{ row.junior_name || schoolName(row.junior_id) }}</template>
            </el-table-column>
            <el-table-column prop="total_score" label="中考总分" width="110" align="right" class-name="mono" />
            <el-table-column prop="tie_seq" label="同分序号" width="100" align="right" class-name="mono" />
          </template>

          <template v-else-if="activeTab === 'plans'">
            <el-table-column label="高中" min-width="170">
              <template #default="{ row }">{{ row.school_name || schoolName(row.school_id) }}</template>
            </el-table-column>
            <el-table-column label="批次" width="110">
              <template #default="{ row }">第 {{ row.batch }} 批</template>
            </el-table-column>
            <el-table-column prop="category" label="计划类别" width="130" />
            <el-table-column prop="initial_quota" label="初始名额" width="110" align="right" class-name="mono" />
            <el-table-column prop="control_line" label="计划控制线" width="120" align="right" class-name="mono" />
          </template>

          <template v-else-if="activeTab === 'qualifications'">
            <el-table-column label="考生" min-width="160">
              <template #default="{ row }">{{ row.candidate_name || candidateName(row.candidate_id) }}</template>
            </el-table-column>
            <el-table-column label="目标高中" min-width="170">
              <template #default="{ row }">{{ row.school_name || schoolName(row.school_id) }}</template>
            </el-table-column>
            <el-table-column label="资格状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.status === 'PASS' ? 'success' : 'danger'">
                  {{ row.status === 'PASS' ? '通过' : '未通过' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="校内考核排名" width="130" align="right" class-name="mono">
              <template #default="{ row }">{{ row.rank ?? '-' }}</template>
            </el-table-column>
          </template>

          <template v-else-if="activeTab === 'volunteers'">
            <el-table-column label="考生" min-width="160">
              <template #default="{ row }">{{ row.candidate_name || candidateName(row.candidate_id) }}</template>
            </el-table-column>
            <el-table-column label="批次" width="110">
              <template #default="{ row }">第 {{ row.batch }} 批</template>
            </el-table-column>
            <el-table-column prop="seq" label="志愿序号" width="100" align="right" class-name="mono" />
            <el-table-column label="目标高中" min-width="180">
              <template #default="{ row }">{{ row.school_name || schoolName(row.target_school_id) }}</template>
            </el-table-column>
          </template>

          <el-table-column label="操作" width="140" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
              <el-popconfirm title="确认删除该记录？" @confirm="handleDelete(row.id)">
                <template #reference>
                  <el-button link type="danger" :loading="deletingId === row.id">删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div class="pagination-row">
        <span class="total-hint tabular">共 {{ total }} 条记录</span>
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="sizes, prev, pager, next"
          @current-change="() => loadTable(false)"
          @size-change="handleSizeChange"
        />
      </div>

      <div v-if="activeTab === 'plans'" class="sub-section">
        <div class="section-head">
          <div>
            <h2 class="section-title">第二批名额分配明细</h2>
          </div>
          <div class="filter-bar">
            <el-select
              v-model="quotaFilterSchoolId"
              placeholder="筛选高中"
              clearable
              filterable
              size="small"
              style="width: 170px"
              @change="handleQuotaFilterChange"
            >
              <el-option v-for="s in quotaHighOptions" :key="s.id" :label="`${s.code} ${s.name}`" :value="s.id" />
            </el-select>
            <el-select
              v-model="quotaFilterJuniorId"
              placeholder="筛选初中"
              clearable
              filterable
              size="small"
              style="width: 170px"
              @change="handleQuotaFilterChange"
            >
              <el-option v-for="s in juniorOptions" :key="s.id" :label="`${s.code} ${s.name}`" :value="s.id" />
            </el-select>
            <el-button size="small" :disabled="quotaHighOptions.length === 0" @click="openQuotaCreate">
              <el-icon><Plus /></el-icon>
              <span>新增名额分配</span>
            </el-button>
          </div>
        </div>
        <div class="table-wrap" role="region" aria-label="第二批名额分配明细表" tabindex="0">
          <el-table v-loading="quotaLoading" :data="quotaRows" border stripe size="small" empty-text="暂无第二批名额分配记录">
            <el-table-column label="高中" min-width="170">
              <template #default="{ row }">{{ row.school_name || schoolName(row.school_id) }}</template>
            </el-table-column>
            <el-table-column label="所属初中" min-width="190">
              <template #default="{ row }">{{ row.junior_name || schoolName(row.junior_id) }}</template>
            </el-table-column>
            <el-table-column prop="plan_id" label="所属计划 ID" width="110" align="right" class-name="mono" />
            <el-table-column prop="initial_quota" label="分配名额" width="110" align="right" class-name="mono" />
            <el-table-column label="操作" width="120" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openQuotaEdit(row)">编辑</el-button>
                <el-popconfirm title="确认删除？" @confirm="handleDeleteQuota(row.id)">
                  <template #reference>
                    <el-button link type="danger" size="small" :loading="deletingQuotaId === row.id">删除</el-button>
                  </template>
                </el-popconfirm>
              </template>
            </el-table-column>
          </el-table>
        </div>
        <div class="pagination-bar">
          <span class="total-hint tabular">共 {{ quotaTotal }} 条</span>
          <el-pagination
            v-model:current-page="quotaPage"
            v-model:page-size="quotaPageSize"
            :total="quotaTotal"
            :page-sizes="[10, 20, 50, 100]"
            layout="sizes, prev, pager, next"
            @current-change="loadQuotas"
            @size-change="handleQuotaSizeChange"
          />
        </div>
      </div>
    </section>

    <el-dialog v-model="formVisible" :title="`${editingId ? '编辑' : '新增'}${currentTabLabel}`" width="520px">
      <el-form ref="formRef" :model="formModel" :rules="formRules" label-width="112px">
        <template v-if="activeTab === 'high_schools' || activeTab === 'junior_schools'">
          <el-form-item label="学校编号" prop="code">
            <el-input v-model.trim="formModel.code" placeholder="如 H1 / J1" />
          </el-form-item>
          <el-form-item label="学校名称" prop="name">
            <el-input v-model.trim="formModel.name" />
          </el-form-item>
          <template v-if="activeTab === 'high_schools'">
            <el-form-item label="统招接收批次" prop="unified_batch">
              <el-radio-group v-model="formModel.unified_batch">
                <el-radio :value="3">第三批</el-radio>
                <el-radio :value="4">第四批</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item v-if="formModel.unified_batch === 3" label="自招资格">
              <el-switch v-model="formModel.self_recruit_flag" />
            </el-form-item>
          </template>
        </template>

        <template v-else-if="activeTab === 'candidates'">
          <el-form-item label="考生号" prop="exam_no">
            <el-input v-model.trim="formModel.exam_no" />
          </el-form-item>
          <el-form-item label="虚构姓名" prop="name">
            <el-input v-model.trim="formModel.name" />
          </el-form-item>
          <el-form-item label="所属初中" prop="junior_id">
            <el-select v-model="formModel.junior_id" style="width: 100%">
              <el-option v-for="s in juniorOptions" :key="s.id" :label="`${s.code} ${s.name}`" :value="s.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="中考总分" prop="total_score">
            <el-input-number v-model="formModel.total_score" :min="0" :max="810" />
          </el-form-item>
          <el-form-item label="同分序号" prop="tie_seq">
            <el-input-number v-model="formModel.tie_seq" :min="1" />
          </el-form-item>
        </template>

        <template v-else-if="activeTab === 'plans'">
          <el-form-item label="批次" prop="batch">
            <el-select v-model="formModel.batch" :disabled="!!editingId" style="width: 100%">
              <el-option v-for="b in BATCH_OPTIONS" :key="b.value" :label="b.label" :value="b.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="高中" prop="school_id">
            <el-select v-model="formModel.school_id" :disabled="!!editingId" style="width: 100%">
              <el-option
                v-for="s in planHighOptions"
                :key="s.id"
                :label="`${s.code} ${s.name}`"
                :value="s.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="计划类别" prop="category">
            <el-select v-model="formModel.category" :disabled="!!editingId" style="width: 100%">
              <el-option
                v-for="c in allowedPlanCategories"
                :key="c.value"
                :label="c.label"
                :value="c.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="初始名额" prop="initial_quota">
            <el-input-number v-model="formModel.initial_quota" :min="0" />
          </el-form-item>
          <el-form-item label="计划控制线" prop="control_line">
            <el-input-number v-model="formModel.control_line" :min="0" :max="810" />
          </el-form-item>
        </template>

        <template v-else-if="activeTab === 'qualifications'">
          <el-form-item label="考生" prop="candidate_id">
            <span v-if="editingId">{{ originalRow.candidate_exam_no || '#' + formModel.candidate_id }} {{ originalRow.candidate_name }}</span>
            <el-select
              v-else
              v-model="formModel.candidate_id"
              filterable
              remote
              reserve-keyword
              placeholder="输入考生姓名或考生号搜索"
              :remote-method="searchCandidates"
              :loading="searchingCands"
              style="width: 100%"
            >
              <el-option
                v-for="c in candidateOptions"
                :key="c.id"
                :label="`${c.exam_no} ${c.name} (${c.total_score}分)`"
                :value="c.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="高中" prop="school_id">
            <el-select v-model="formModel.school_id" :disabled="!!editingId" style="width: 100%">
              <el-option
                v-for="s in schoolsForBatch(1)"
                :key="s.id"
                :label="`${s.code} ${s.name}`"
                :value="s.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="状态" prop="status">
            <el-radio-group v-model="formModel.status">
              <el-radio value="PASS">通过</el-radio>
              <el-radio value="FAIL">未通过</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="考核排名" prop="rank">
            <el-input-number
              v-model="formModel.rank"
              :min="1"
              :disabled="formModel.status === 'FAIL'"
              placeholder="未通过可留空"
            />
          </el-form-item>
        </template>

        <template v-else-if="activeTab === 'volunteers'">
          <el-form-item label="考生" prop="candidate_id">
            <span v-if="editingId">{{ originalRow.candidate_exam_no || '#' + formModel.candidate_id }} {{ originalRow.candidate_name }}</span>
            <el-select
              v-else
              v-model="formModel.candidate_id"
              filterable
              remote
              reserve-keyword
              placeholder="输入考生姓名或考生号搜索"
              :remote-method="searchCandidates"
              :loading="searchingCands"
              style="width: 100%"
            >
              <el-option
                v-for="c in candidateOptions"
                :key="c.id"
                :label="`${c.exam_no} ${c.name} (${c.total_score}分)`"
                :value="c.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="批次" prop="batch">
            <el-select v-model="formModel.batch" :disabled="!!editingId" style="width: 100%">
              <el-option v-for="b in BATCH_OPTIONS" :key="b.value" :label="b.label" :value="b.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="志愿序号" prop="seq">
            <el-input-number v-model="formModel.seq" :min="1" :max="volunteerSeqMax" />
            <span class="field-hint">当前批次上限 {{ volunteerSeqMax }}</span>
          </el-form-item>
          <el-form-item label="目标高中" prop="target_school_id">
            <el-select v-model="formModel.target_school_id" style="width: 100%">
              <el-option v-for="s in schoolsForBatch(formModel.batch)" :key="s.id" :label="`${s.code} ${s.name}`" :value="s.id" />
            </el-select>
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="quotaDialogVisible"
      :title="editingQuotaId ? '编辑第二批名额分配' : '新增第二批名额分配'"
      width="460px"
    >
      <el-form ref="quotaFormRef" :model="quotaForm" :rules="quotaRules" label-width="100px">
        <el-form-item label="目标高中" prop="school_id">
          <el-select v-model="quotaForm.school_id" :disabled="!!editingQuotaId" style="width: 100%" @change="syncQuotaPlanId">
            <el-option
              v-for="s in quotaHighOptions"
              :key="s.id"
              :label="`${s.code} ${s.name}`"
              :value="s.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="绑定计划">
          <span>{{ selectedPool ? `计划 ${selectedPool.id}，总额 ${selectedPool.initial_quota} 人` : '未匹配到名额分配池' }}</span>
        </el-form-item>
        <el-form-item label="生源初中" prop="junior_id">
          <el-select v-model="quotaForm.junior_id" :disabled="!!editingQuotaId" style="width: 100%">
            <el-option v-for="s in juniorOptions" :key="s.id" :label="`${s.code} ${s.name}`" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="分配名额" prop="initial_quota">
          <el-input-number v-model="quotaForm.initial_quota" :min="1" />
          <span v-if="selectedPool" class="field-hint">本行最多可分配 {{ quotaAvailable }} 人</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="quotaDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingQuota" @click="submitQuota">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importVisible" title="批量导入与逐行校验" width="660px">
      <div class="import-box">
        <p v-if="appStore.mockMode">按模板追加 UTF-8 CSV 或 XLSX 首张表。刷新页面将重置演示数据。</p>
        <div class="import-row">
          <label class="import-label" for="import-entity-select">导入实体</label>
          <el-select id="import-entity-select" v-model="importEntity" style="width: 240px">
            <el-option v-for="item in TEMPLATE_ENTITIES" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </div>
        <div class="import-row">
          <label class="import-label" for="import-file-input">数据文件</label>
          <input id="import-file-input" ref="fileInputRef" type="file" accept=".xlsx,.csv" @change="onFilePick" />
        </div>
        <div class="toolbar-actions" style="margin-top: 12px">
          <el-button type="primary" :loading="importing" @click="submitImport(false)">上传并校验导入</el-button>
          <el-button type="warning" plain :loading="importing" @click="submitImport(true)">
            导入异常样例
          </el-button>
        </div>
      </div>

      <div
        v-if="importErrors.length > 0"
        ref="errorSummaryRef"
        class="error-summary"
        role="alert"
        tabindex="-1"
      >
        <div class="error-summary-title">
          <el-icon><CircleCloseFilled /></el-icon>
          <span>校验未通过：共拦截 {{ importErrors.length }} 处异常（整批未写入）</span>
        </div>
        <el-table :data="importErrors" border size="small">
          <el-table-column prop="row" label="行号" width="80" align="right" class-name="mono" />
          <el-table-column prop="field" label="字段" width="130" class-name="mono" />
          <el-table-column prop="code" label="错误码" width="160" class-name="mono" />
          <el-table-column prop="message" label="拒绝原因" min-width="200" />
        </el-table>
      </div>
    </el-dialog>

    <el-dialog
      v-model="genVisible" title="生成虚构数据" width="480px"
      :show-close="!generating" :close-on-click-modal="!generating" :close-on-press-escape="!generating"
    >
      <p v-if="appStore.mockMode">生成后替换当前基础数据，保留本次会话的历史运行。小样例固定使用种子 2026。</p>
      <el-alert
        v-else type="warning" show-icon :closable="false"
        title="生成将替换数据库中的全部基础数据"
        description="仅支持 2026 年。已有模拟记录或其他年度数据时无法生成。"
      />
      <el-form :model="genForm" label-width="96px" :disabled="generating">
        <el-form-item label="数据档位">
          <el-radio-group v-model="genForm.scale">
            <el-radio value="small">small（16 考生）</el-radio>
            <el-radio value="medium">medium（2000 考生）</el-radio>
            <el-radio value="large" :disabled="appStore.mockMode">large（15 万考生，需后端）</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="随机种子">
          <el-input-number v-model="genForm.seed" :min="1" :max="999999" :disabled="appStore.mockMode && genForm.scale === 'small'" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="generating" @click="genVisible = false">关闭</el-button>
        <el-button type="primary" :loading="generating" @click="submitGenerate">检查并生成</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="batchLineVisible"
      title="批量设置控制线"
      width="440px"
      :show-close="!savingBatchLine"
      :close-on-click-modal="!savingBatchLine"
      :close-on-press-escape="!savingBatchLine"
    >
      <el-form :model="batchLineForm" label-width="96px" :disabled="savingBatchLine">
        <el-form-item label="作用范围">
          <el-select v-model="batchLineForm.batch" style="width: 100%">
            <el-option label="全部批次" value="ALL" />
            <el-option v-for="b in BATCH_OPTIONS" :key="b.value" :label="b.label" :value="b.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="更新方式">
          <el-radio-group v-model="batchLineForm.mode">
            <el-radio value="RAISE_ONLY">仅抬高低于目标值的计划</el-radio>
            <el-radio value="SET_ALL">统一覆盖为目标值</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="目标控制线">
          <el-input-number v-model="batchLineForm.control_line" :min="0" :max="810" :step="1" :precision="0" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="savingBatchLine" @click="batchLineVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingBatchLine" @click="submitBatchLine">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DataManagementError, generateWithConfirmation, updateFields } from '@/api/dataManagement'
import { api } from '@/api/client'
import { BATCH_OPTIONS } from '@/constants/reasons'
import { fetchAllPages } from '@/api/adapter'
import { BATCH_VOL_LIMIT } from '@/utils/bands'
import { useAppStore } from '@/stores/app'

const TEMPLATE_ENTITIES = [
  { value: 'schools', label: '学校（高中/初中）' },
  { value: 'candidates', label: '考生' },
  { value: 'plans', label: '招生计划' },
  { value: 'quota_allocations', label: '第二批名额分配' },
  { value: 'qualifications', label: '自主招生资格' },
  { value: 'volunteers', label: '志愿' }
]

const PLAN_CATEGORIES = [
  { value: 'SELF', label: 'SELF（自主招生）' },
  { value: 'QUOTA_POOL', label: 'QUOTA_POOL（名额分配池）' },
  { value: 'UNIFIED', label: 'UNIFIED（统招）' }
]

const appStore = useAppStore()
const activeTab = ref('high_schools')
const keyword = ref('')
const page = ref(1)
const pageSize = ref(20)
const total = ref(0)
const rows = ref([])
const quotaRows = ref([])
const quotaPage = ref(1)
const quotaPageSize = ref(20)
const quotaTotal = ref(0)
const quotaLoading = ref(false)
const quotaFilterSchoolId = ref(null)
const quotaFilterJuniorId = ref(null)
const quotaPoolAssigned = ref(null)
const allSchools = ref([])
const allPlans = ref([])
let lookupsLoaded = false
let quotaReqSeq = 0
let poolAssignedReqSeq = 0
const candidateOptions = ref([])
const searchingCands = ref(false)
const loading = ref(false)
const loadError = ref('')
const deletingId = ref(null)
const deletingQuotaId = ref(null)

const formRef = ref(null)
const formVisible = ref(false)
const editingId = ref(null)
const originalRow = ref(null)
const saving = ref(false)
const formModel = ref({})

const quotaFormRef = ref(null)
const quotaDialogVisible = ref(false)
const editingQuotaId = ref(null)
let originalQuota
const savingQuota = ref(false)
const quotaForm = ref({ plan_id: null, school_id: null, junior_id: null, initial_quota: 1 })

const templateFormat = ref(appStore.mockMode ? 'csv' : 'xlsx')
const importVisible = ref(false)
const importEntity = ref('candidates')
const importing = ref(false)
const fileInputRef = ref(null)
const selectedFile = ref(null)
const importErrors = ref([])
const errorSummaryRef = ref(null)

const genVisible = ref(false)
const generating = ref(false)
const genForm = ref({ scale: 'small', seed: 2026 })

const batchLineVisible = ref(false)
const savingBatchLine = ref(false)
const batchLineForm = ref({ batch: 'ALL', mode: 'RAISE_ONLY', control_line: 492 })

watch(() => genForm.value.scale, (scale) => {
  if (appStore.mockMode && scale === 'small') genForm.value.seed = 2026
})

const tabLabels = {
  high_schools: '高中',
  junior_schools: '初中',
  candidates: '考生',
  plans: '招生计划',
  qualifications: '自招资格',
  volunteers: '志愿'
}

const currentTabLabel = computed(() => tabLabels[activeTab.value] || '')
const highOptions = computed(() => allSchools.value.filter((s) => s.type === 'HIGH'))
const juniorOptions = computed(() => allSchools.value.filter((s) => s.type === 'JUNIOR'))
const batch3HighOptions = computed(() => highOptions.value.filter((s) => s.unified_batch === 3))
const batch4HighOptions = computed(() => highOptions.value.filter((s) => s.unified_batch === 4))

const quotaPoolPlans = computed(() =>
  allPlans.value.filter((p) => p.batch === 2 && p.category === 'QUOTA_POOL')
)

const quotaHighOptions = computed(() => {
  const ids = new Set(quotaPoolPlans.value.map((p) => p.school_id))
  return batch3HighOptions.value.filter((s) => ids.has(s.id))
})

const selectedPool = computed(() => quotaPoolPlans.value.find((p) => p.id === quotaForm.value.plan_id))
const quotaAvailable = computed(() => {
  const pool = selectedPool.value
  if (!pool) return 0
  const baseAssigned = quotaPoolAssigned.value ?? pool.allocated_quota_sum ?? 0
  const selfUsed = editingQuotaId.value && originalQuota?.plan_id === pool.id ? Number(originalQuota.initial_quota || 0) : 0
  return Number(pool.initial_quota || 0) - (baseAssigned - selfUsed)
})

function schoolsForBatch(batch) {
  const ids = new Set(allPlans.value.filter((p) => p.batch === batch).map((p) => p.school_id))
  return highOptions.value.filter((s) => ids.has(s.id))
}

const planHighOptions = computed(() => {
  const b = Number(formModel.value.batch)
  if (b === 1) return batch3HighOptions.value.filter((s) => s.self_recruit_flag)
  if (b === 2 || b === 3) return batch3HighOptions.value
  if (b === 4) return batch4HighOptions.value
  return highOptions.value
})

const allowedPlanCategories = computed(() => {
  const b = Number(formModel.value.batch)
  if (b === 1) return PLAN_CATEGORIES.filter((c) => c.value === 'SELF')
  if (b === 2) return PLAN_CATEGORIES.filter((c) => c.value === 'QUOTA_POOL')
  return PLAN_CATEGORIES.filter((c) => c.value === 'UNIFIED')
})

const volunteerSeqMax = computed(() => BATCH_VOL_LIMIT[Number(formModel.value.batch)] || 6)

const formRules = computed(() => {
  if (activeTab.value === 'high_schools') {
    return {
      code: [{ required: true, message: '请输入学校编号', trigger: 'blur' }],
      name: [{ required: true, message: '请输入学校名称', trigger: 'blur' }],
      unified_batch: [{ required: true, message: '请选择统招接收批次', trigger: 'change' }]
    }
  }
  if (activeTab.value === 'junior_schools') {
    return {
      code: [{ required: true, message: '请输入初中编号', trigger: 'blur' }],
      name: [{ required: true, message: '请输入初中名称', trigger: 'blur' }]
    }
  }
  if (activeTab.value === 'candidates') {
    return {
      exam_no: [{ required: true, message: '请输入考生号', trigger: 'blur' }],
      name: [{ required: true, message: '请输入虚构姓名', trigger: 'blur' }],
      junior_id: [{ required: true, message: '请选择所属初中', trigger: 'change' }],
      total_score: [{ required: true, message: '请输入总分', trigger: 'change' }],
      tie_seq: [{ required: true, message: '请输入同分序号', trigger: 'change' }]
    }
  }
  if (activeTab.value === 'plans') {
    return {
      batch: [{ required: true, message: '请选择批次', trigger: 'change' }],
      school_id: [{ required: true, message: '请选择高中', trigger: 'change' }],
      category: [{ required: true, message: '请选择计划类别', trigger: 'change' }],
      initial_quota: [{ required: true, message: '请输入初始名额', trigger: 'change' }],
      control_line: [{ required: true, message: '请输入计划控制线', trigger: 'change' }]
    }
  }
  if (activeTab.value === 'qualifications') {
    return {
      candidate_id: [{ required: true, message: '请选择考生', trigger: 'change' }],
      school_id: [{ required: true, message: '请选择高中', trigger: 'change' }],
      status: [{ required: true, message: '请选择资格状态', trigger: 'change' }],
      rank: [
        {
          validator: (_rule, val, cb) => {
            if (formModel.value.status === 'PASS' && (!val || val < 1)) {
              cb(new Error('资格通过时考核排名必填且 >= 1'))
            } else {
              cb()
            }
          },
          trigger: 'change'
        }
      ]
    }
  }
  return {
    candidate_id: [{ required: true, message: '请选择考生', trigger: 'change' }],
    batch: [{ required: true, message: '请选择批次', trigger: 'change' }],
    seq: [{ required: true, message: '请输入志愿序号', trigger: 'change' }],
    target_school_id: [{ required: true, message: '请选择目标高中', trigger: 'change' }]
  }
})

const quotaRules = {
  school_id: [{ required: true, message: '请选择目标高中', trigger: 'change' }],
  junior_id: [{ required: true, message: '请选择生源初中', trigger: 'change' }],
  initial_quota: [{ required: true, message: '请输入分配名额', trigger: 'change' }]
}

watch(
  () => formModel.value.unified_batch,
  (val) => {
    if (activeTab.value === 'high_schools' && val === 4) {
      formModel.value.self_recruit_flag = false
    }
  }
)

watch(
  () => formModel.value.batch,
  (b) => {
    if (!formVisible.value || editingId.value) return
    if (activeTab.value === 'plans') {
      if (b === 1) formModel.value.category = 'SELF'
      else if (b === 2) formModel.value.category = 'QUOTA_POOL'
      else formModel.value.category = 'UNIFIED'
      const allowedIds = new Set(planHighOptions.value.map((s) => s.id))
      if (formModel.value.school_id && !allowedIds.has(formModel.value.school_id)) {
        formModel.value.school_id = planHighOptions.value[0]?.id ?? null
      }
    } else if (activeTab.value === 'volunteers') {
      const maxSeq = BATCH_VOL_LIMIT[Number(b)] || 6
      if (formModel.value.seq > maxSeq) formModel.value.seq = maxSeq
      if (!schoolsForBatch(b).some((s) => s.id === formModel.value.target_school_id)) {
        formModel.value.target_school_id = null
      }
    }
  }
)

watch(
  () => formModel.value.status,
  (st) => {
    if (activeTab.value === 'qualifications' && st === 'FAIL') {
      formModel.value.rank = null
    }
  }
)

function schoolName(id) {
  const s = allSchools.value.find((x) => x.id === id)
  return s ? `${s.code} ${s.name}` : `#${id}`
}

function candidateName(id) {
  const c = candidateOptions.value.find((x) => x.id === id)
  return c ? `${c.name} (${c.total_score}分)` : `#${id}`
}

function entityApiPath() {
  if (activeTab.value === 'high_schools' || activeTab.value === 'junior_schools') return 'schools'
  return activeTab.value
}

async function searchCandidates(query = '') {
  searchingCands.value = true
  try {
    const res = await api.listEntities('candidates', {
      keyword: query?.trim() || undefined,
      page: 1,
      page_size: 50
    })
    candidateOptions.value = res.items || []
  } catch {
    candidateOptions.value = []
  } finally {
    searchingCands.value = false
  }
}

async function loadLookups(force = false) {
  if (lookupsLoaded && !force) return
  const [schools, plans] = await Promise.all([
    fetchAllPages((p) => api.listEntities('schools', p)),
    fetchAllPages((p) => api.listEntities('plans', p))
  ])
  allSchools.value = schools
  allPlans.value = plans
  lookupsLoaded = true
}

async function loadQuotas() {
  const seq = ++quotaReqSeq
  quotaLoading.value = true
  try {
    const params = { page: quotaPage.value, page_size: quotaPageSize.value }
    if (quotaFilterSchoolId.value) params.school_id = quotaFilterSchoolId.value
    if (quotaFilterJuniorId.value) params.junior_id = quotaFilterJuniorId.value
    const res = await api.listEntities('quota-allocations', params)
    if (seq !== quotaReqSeq) return
    quotaRows.value = res.items || []
    quotaTotal.value = res.total ?? quotaRows.value.length
  } catch (err) {
    if (seq === quotaReqSeq) loadError.value = err.message || '加载名额分配失败'
  } finally {
    if (seq === quotaReqSeq) quotaLoading.value = false
  }
}

async function loadPoolAssigned(planId) {
  const seq = ++poolAssignedReqSeq
  const pool = quotaPoolPlans.value.find((p) => p.id === planId)
  if (!pool) {
    quotaPoolAssigned.value = 0
    return
  }
  if (pool.allocated_quota_sum != null) {
    quotaPoolAssigned.value = Number(pool.allocated_quota_sum)
    return
  }
  quotaPoolAssigned.value = null
  try {
    const items = await fetchAllPages((p) => api.listEntities('quota-allocations', { ...p, plan_id: planId }))
    if (seq !== poolAssignedReqSeq) return
    quotaPoolAssigned.value = items.reduce((sum, q) => sum + Number(q.initial_quota || 0), 0)
  } catch {
    if (seq === poolAssignedReqSeq) quotaPoolAssigned.value = 0
  }
}

async function loadTable(forceLookups = false) {
  loading.value = true
  loadError.value = ''
  try {
    await loadLookups(forceLookups)
    const params = { page: page.value, page_size: pageSize.value }
    if (keyword.value.trim()) params.keyword = keyword.value.trim()
    if (activeTab.value === 'high_schools') params.school_type = 'HIGH'
    if (activeTab.value === 'junior_schools') params.school_type = 'JUNIOR'
    const res = await api.listEntities(entityApiPath(), params)
    rows.value = res.items || []
    total.value = res.total ?? rows.value.length

    if (activeTab.value === 'plans') {
      await loadQuotas()
    }
  } catch (err) {
    loadError.value = err.message || '加载基础数据失败'
  } finally {
    loading.value = false
  }
}

function refreshAll() {
  return loadTable(true)
}

function handleQuotaFilterChange() {
  quotaPage.value = 1
  loadQuotas()
}

function handleQuotaSizeChange() {
  quotaPage.value = 1
  loadQuotas()
}

function handleSearch() {
  page.value = 1
  loadTable()
}

function handleSizeChange() {
  page.value = 1
  loadTable()
}

function handleTabChange() {
  page.value = 1
  keyword.value = ''
  loadTable()
}

async function openCreate() {
  editingId.value = null
  if (['qualifications', 'volunteers'].includes(activeTab.value) && !candidateOptions.value.length) {
    await searchCandidates('')
  }
  if (activeTab.value === 'high_schools') {
    formModel.value = { code: '', name: '', type: 'HIGH', unified_batch: 3, self_recruit_flag: false }
  } else if (activeTab.value === 'junior_schools') {
    formModel.value = { code: '', name: '', type: 'JUNIOR', unified_batch: null, self_recruit_flag: false }
  } else if (activeTab.value === 'candidates') {
    formModel.value = { exam_no: '', name: '', junior_id: juniorOptions.value[0]?.id ?? null, total_score: 650, tie_seq: 1 }
  } else if (activeTab.value === 'plans') {
    formModel.value = {
      school_id: batch3HighOptions.value[0]?.id ?? highOptions.value[0]?.id ?? null,
      batch: 3,
      category: 'UNIFIED',
      initial_quota: 2,
      control_line: 492
    }
  } else if (activeTab.value === 'qualifications') {
    formModel.value = {
      candidate_id: candidateOptions.value[0]?.id ?? null,
      school_id: schoolsForBatch(1)[0]?.id ?? null,
      status: 'PASS',
      rank: 1
    }
  } else {
    formModel.value = {
      candidate_id: candidateOptions.value[0]?.id ?? null,
      batch: 3,
      seq: 1,
      target_school_id: schoolsForBatch(3)[0]?.id ?? null
    }
  }
  formVisible.value = true
  await nextTick()
  formRef.value?.clearValidate()
}

async function openEdit(row) {
  originalRow.value = { ...row }
  editingId.value = row.id
  const fields = {
    schools: ['code', 'name', 'type', 'unified_batch', 'self_recruit_flag'],
    candidates: ['exam_no', 'name', 'junior_id', 'total_score', 'tie_seq'],
    plans: ['batch', 'school_id', 'category', 'initial_quota', 'control_line'],
    qualifications: ['candidate_id', 'school_id', 'status', 'rank'],
    volunteers: ['candidate_id', 'batch', 'seq', 'target_school_id']
  }
  formModel.value = Object.fromEntries(fields[entityApiPath()].map((key) => [key, row[key]]))
  formVisible.value = true
  await nextTick()
  formRef.value?.clearValidate()
}

function openBatchLineDialog() {
  batchLineForm.value = { batch: 'ALL', mode: 'RAISE_ONLY', control_line: 492 }
  batchLineVisible.value = true
}

async function submitBatchLine() {
  const target = batchLineForm.value.control_line
  if (!Number.isInteger(target) || target < 0 || target > 810) {
    ElMessage.warning('请输入 0 至 810 的整数')
    return
  }
  savingBatchLine.value = true
  try {
    const res = await api.updatePlanControlLine({
      year: 2026,
      control_line: target,
      batch: batchLineForm.value.batch === 'ALL' ? null : Number(batchLineForm.value.batch),
      mode: batchLineForm.value.mode
    })
    ElMessage.success(`已更新 ${res.updated} 条计划控制线`)
    batchLineVisible.value = false
    await loadTable(true)
  } catch {
    return
  } finally {
    savingBatchLine.value = false
  }
}

async function submitForm() {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  saving.value = true
  try {
    const path = entityApiPath()
    if (editingId.value) {
      await api.updateEntity(path, editingId.value, updateFields(path, originalRow.value, formModel.value))
    } else {
      await api.createEntity(path, formModel.value)
    }
    ElMessage.success('已保存')
    formVisible.value = false
    await loadTable(['schools', 'plans'].includes(path))
  } catch (err) {
    if (err instanceof DataManagementError) ElMessage.error(err.message)
  } finally {
    saving.value = false
  }
}

async function handleDelete(id) {
  deletingId.value = id
  try {
    await api.deleteEntity(entityApiPath(), id)
    ElMessage.success('已删除')
    await loadTable(['schools', 'plans'].includes(entityApiPath()))
  } catch {
  } finally {
    deletingId.value = null
  }
}

function syncQuotaPlanId(schoolId) {
  const matched = quotaPoolPlans.value.find((p) => p.school_id === schoolId)
  quotaForm.value.plan_id = matched ? matched.id : null
  loadPoolAssigned(quotaForm.value.plan_id)
}

async function openQuotaCreate() {
  editingQuotaId.value = null
  originalQuota = null
  const firstHighId = quotaHighOptions.value[0]?.id ?? null
  quotaForm.value = {
    plan_id: null,
    school_id: firstHighId,
    junior_id: juniorOptions.value[0]?.id ?? null,
    initial_quota: 1
  }
  syncQuotaPlanId(firstHighId)
  quotaDialogVisible.value = true
  await nextTick()
  quotaFormRef.value?.clearValidate()
}

async function openQuotaEdit(row) {
  editingQuotaId.value = row.id
  quotaForm.value = {
    plan_id: row.plan_id,
    school_id: row.school_id,
    junior_id: row.junior_id,
    initial_quota: row.initial_quota
  }
  if (!quotaForm.value.plan_id) syncQuotaPlanId(row.school_id)
  else loadPoolAssigned(quotaForm.value.plan_id)
  originalQuota = { ...quotaForm.value }
  quotaDialogVisible.value = true
  await nextTick()
  quotaFormRef.value?.clearValidate()
}

async function submitQuota() {
  if (!quotaFormRef.value) return
  try {
    await quotaFormRef.value.validate()
  } catch {
    return
  }
  if (!quotaForm.value.plan_id) {
    ElMessage.warning('所选高中尚未配置第二批 QUOTA_POOL 招生计划')
    return
  }
  if (quotaForm.value.initial_quota > quotaAvailable.value) {
    ElMessage.error(`超过第二批计划，本行最多可分配 ${quotaAvailable.value} 人`)
    return
  }
  savingQuota.value = true
  try {
    if (editingQuotaId.value) {
      const changes = updateFields('quota-allocations', originalQuota, quotaForm.value)
      await api.updateEntity('quota-allocations', editingQuotaId.value, changes)
      ElMessage.success('已更新名额分配')
    } else {
      await api.createEntity('quota-allocations', quotaForm.value)
      ElMessage.success('已添加名额分配')
    }
    quotaDialogVisible.value = false
    await loadTable(true)
  } catch (err) {
    if (err instanceof DataManagementError) ElMessage.error(err.message)
  } finally {
    savingQuota.value = false
  }
}

async function handleDeleteQuota(id) {
  deletingQuotaId.value = id
  try {
    await api.deleteEntity('quota-allocations', id)
    ElMessage.success('已删除')
    if (quotaRows.value.length === 1 && quotaPage.value > 1) quotaPage.value -= 1
    await loadTable(true)
  } catch {
  } finally {
    deletingQuotaId.value = null
  }
}

async function handleDownloadTemplate(entity) {
  try {
    const blob = await api.downloadTemplate(entity, templateFormat.value)
    const isCsv = (blob.type || '').includes('csv')
    const ext = isCsv ? 'csv' : templateFormat.value
    if (templateFormat.value === 'xlsx' && isCsv) {
      ElMessage.info('Mock 模式已导出为 CSV 模板')
    }
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${entity}_template.${ext}`
    a.click()
    URL.revokeObjectURL(url)
  } catch {
  }
}

function openImportDialog() {
  importErrors.value = []
  selectedFile.value = null
  if (fileInputRef.value) fileInputRef.value.value = ''
  importVisible.value = true
}

function onFilePick(e) {
  selectedFile.value = e.target.files?.[0] || null
}

async function submitImport(demoDirty) {
  if (!demoDirty && !selectedFile.value) {
    ElMessage.warning('请先选择导入文件')
    return
  }
  importing.value = true
  importErrors.value = []
  try {
    const fd = new FormData()
    fd.append('entity', importEntity.value)
    if (selectedFile.value) fd.append('file', selectedFile.value)
    if (demoDirty) fd.append('demo_dirty', 'true')
    const res = await api.importData(fd)
    ElMessage.success(res.message || '导入校验通过')
    importVisible.value = false
    candidateOptions.value = []
    page.value = 1
    quotaPage.value = 1
    keyword.value = ''
    await loadTable(true)
  } catch (err) {
    const errs = err.response?.data?.errors
    if (Array.isArray(errs)) {
      importErrors.value = errs
      await nextTick()
      errorSummaryRef.value?.focus()
    } else if (!err.response) {
      ElMessage.error(err.message || '导入失败')
    }
  } finally {
    importing.value = false
  }
}

async function submitGenerate() {
  if (generating.value) return
  generating.value = true
  const mock = appStore.mockMode
  const isCurrent = () => genVisible.value && appStore.mockMode === mock
  try {
    if (appStore.mockMode && genForm.value.scale === 'small') genForm.value.seed = 2026
    const confirm = message => ElMessageBox.confirm(message, '确认替换基础数据', {
      type: 'warning',
      confirmButtonText: '替换并生成',
      cancelButtonText: '取消',
      autofocus: false
    }).then(() => true, () => false)
    const res = await generateWithConfirmation(api, genForm.value, mock, confirm, isCurrent)
    if (!res || !isCurrent()) return
    const s = res.summary
    ElMessage.success(s ? `已生成 ${s.schools} 所学校、${s.candidates} 名考生` : '虚构数据已生成')
    genVisible.value = false
    candidateOptions.value = []
    keyword.value = ''
    page.value = 1
    quotaPage.value = 1
    quotaFilterSchoolId.value = null
    quotaFilterJuniorId.value = null
    if (res.run_id) appStore.setActiveRun(res.run_id)
    await Promise.all([loadTable(true), appStore.refreshRuns()])
  } catch (err) {
    if (isCurrent() && err instanceof DataManagementError) ElMessage.error(err.message)
  } finally {
    generating.value = false
  }
}

watch(
  () => appStore.mockMode,
  () => {
    formVisible.value = false
    quotaDialogVisible.value = false
    batchLineVisible.value = false
    genVisible.value = false
    templateFormat.value = appStore.mockMode ? 'csv' : 'xlsx'
    genForm.value.scale = 'small'
    candidateOptions.value = []
    page.value = 1
    quotaPage.value = 1
    quotaFilterSchoolId.value = null
    quotaFilterJuniorId.value = null
    lookupsLoaded = false
    loadTable(true)
  }
)

onBeforeUnmount(() => { genVisible.value = false })
onMounted(loadTable)
</script>

<style scoped>
.toolbar-actions .el-button {
  margin-left: 0;
}

@media (max-width: 540px) {
  .toolbar-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    width: 100%;
  }
  .toolbar-actions .el-button:last-child {
    grid-column: 1 / -1;
  }
  .pagination-row {
    flex-wrap: wrap;
  }
  .surface-card {
    padding: 14px;
  }
}

.tab-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  flex-wrap: wrap;
  margin-bottom: var(--space-3);
}

.entity-tabs {
  flex: 1;
  min-width: 0;
}

.entity-tabs :deep(.el-tabs__header) {
  margin-bottom: 0;
}

.filter-bar {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.table-wrap {
  overflow-x: auto;
}

.pagination-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: var(--space-4);
  flex-wrap: wrap;
  gap: var(--space-3);
}

.total-hint {
  font-size: 0.875rem;
  color: var(--color-text-muted);
}

.sub-section {
  margin-top: var(--space-6);
  padding-top: var(--space-5);
  border-top: 1px solid var(--color-border);
}

.tpl-popover {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.tpl-format-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--color-border);
}

.tpl-label {
  font-size: 0.8125rem;
  color: var(--color-text-secondary);
}

.tpl-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.tpl-item-btn {
  justify-content: flex-start;
  margin-left: 0 !important;
}

.field-hint {
  margin-left: var(--space-2);
  font-size: 0.75rem;
  color: var(--color-text-muted);
}

.import-box {
  padding: var(--space-4);
  background: var(--color-bg-subtle);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-md);
}

.import-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-3);
  flex-wrap: wrap;
}

.import-label {
  width: 72px;
  font-size: 0.875rem;
  color: var(--color-text-secondary);
}

.error-summary {
  margin-top: var(--space-4);
  padding: var(--space-4);
  background: var(--color-status-danger-bg);
  border: 1px solid var(--color-status-danger-border);
  border-radius: var(--radius-md);
}

.error-summary-title {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-status-danger);
  font-weight: 600;
  font-size: 0.875rem;
  margin-bottom: var(--space-3);
}
</style>
