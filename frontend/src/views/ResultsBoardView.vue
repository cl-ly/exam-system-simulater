<template>
  <div class="page-shell">
    <div class="page-header">
      <h1 class="page-title">录取结果</h1>
      <div class="toolbar-actions">
        <el-select
          :model-value="selectedRunId"
          aria-label="选择模拟记录"
          filterable
          placeholder="选择模拟记录"
          class="record-select"
          @change="selectRecord"
        >
          <el-option
            v-for="r in appStore.runs"
            :key="r.id"
            :label="recordLabel(r)"
            :value="r.id"
          />
        </el-select>
        <el-button :loading="loading" @click="initPage">
          <el-icon><Refresh /></el-icon>
          <span>刷新</span>
        </el-button>

        <el-dropdown @command="handleExport">
          <el-button :disabled="!ready">
            <el-icon><Download /></el-icon>
            <span>导出结果</span>
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="xlsx">导出 Excel (.xlsx)</el-dropdown-item>
              <el-dropdown-item command="csv">导出 CSV (.csv)</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </div>

    <el-skeleton v-if="loading" :rows="5" animated />
    <el-empty v-else-if="!ready" :description="emptyMessage">
      <el-button v-if="loadError" @click="initPage">重新加载</el-button>
      <el-button type="primary" @click="router.push('/')">返回首页</el-button>
      <el-button @click="router.push('/run')">开始模拟</el-button>
    </el-empty>

    <template v-else>
      <section class="surface-card lookup" aria-label="查询考生录取过程">
        <div v-if="!completed" class="partial-run">
          已完成第 {{ finishedBatch }} 批，当前为阶段结果。
          <router-link :to="{ path: '/run', query: { run: selectedRunId } }">继续第 {{ finishedBatch + 1 }} 批</router-link>
        </div>
        <div class="lookup-search">
          <form role="search" @submit.prevent="findCandidate">
            <el-input
              v-model="searchTerm"
              placeholder="输入考生姓名或考生号"
              aria-label="输入考生姓名或考生号"
              size="large"
              clearable
              @input="clearSearch"
            >
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <el-button type="primary" size="large" :loading="searching" native-type="submit">查考生</el-button>
          </form>
          <div v-if="searchMessage" role="status" class="search-note">{{ searchMessage }}</div>
        </div>
        <div v-if="suggestions.length" class="suggestions">
          <span>{{ matches ? '匹配考生' : '快速查看' }}</span>
          <button v-for="row in suggestions" :key="row.id" type="button" @click="openTrace(row)">
            {{ row.name }} · {{ matches ? row.exam_no : row.total_score + ' 分' }}
          </button>
        </div>
      </section>

      <div class="kpi-grid">
        <el-tooltip content="各校初始总计划合计，不含一二批结转重复计数" placement="top">
          <div class="kpi-card">
            <span class="kpi-label">招生总计划数</span>
            <span class="kpi-value tabular">{{ overview.total_quota ?? overview.total_effective }}</span>
          </div>
        </el-tooltip>
        <div class="kpi-card">
          <span class="kpi-label">已录取人数</span>
          <span class="kpi-value tabular is-success">{{ overview.total_admitted }}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">计划完成率</span>
          <span class="kpi-value tabular is-accent">{{ overview.completion_rate }}%</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">{{ completed ? '未录取人数' : '暂未录取人数' }}</span>
          <span class="kpi-value tabular is-warn">{{ overview.unadmitted_count }}</span>
        </div>
      </div>

      <div class="charts-grid">
        <section class="surface-card chart-card" role="region" aria-label="各梯度考生分布、录取人数与录取率图">
          <div class="section-head">
            <h2 class="section-title">各梯度录取情况</h2>
            <div class="chart-meta">
              <span v-if="scoreChartSummary" class="rule-meta tabular">{{ scoreChartSummary }}</span>
              <span v-if="runRuleParams" class="rule-meta mono">
                G1={{ runRuleParams.line_g1 }} · Δ={{ runRuleParams.line_delta }} · L={{ runRuleParams.line_min }}
              </span>
            </div>
          </div>
          <div ref="scoreChartRef" class="chart-canvas" />
        </section>

        <section class="surface-card chart-card" role="region" aria-label="各批次计划、结转与完成率对比图">
          <div class="section-head">
            <h2 class="section-title">各批次计划与完成情况</h2>
            <span v-if="batchChartSummary" class="rule-meta tabular">{{ batchChartSummary }}</span>
          </div>
          <div ref="batchChartRef" class="chart-canvas" />
          <div v-if="batchSummaryRows.length" class="batch-strip" aria-label="各批次最低分与末位考生">
            <div v-for="item in batchSummaryRows" :key="item.batch" class="batch-strip-item">
              <div class="batch-strip-head">
                <strong>{{ batchShortName(item.batch) }}</strong>
                <span class="mono">{{ item.rate }}%</span>
              </div>
              <div class="batch-strip-line tabular">
                最低分 <strong class="mono">{{ item.min_score ?? '无' }}</strong>
                <template v-if="item.transferred_in"> · 转入 <span class="mono">{{ fmtNum(item.transferred_in) }}</span></template>
                <template v-if="item.transferred_out"> · 转出 <span class="mono">{{ fmtNum(item.transferred_out) }}</span></template>
                <template v-if="item.remain"> · 剩余 <span class="mono">{{ fmtNum(item.remain) }}</span></template>
              </div>
              <div class="batch-strip-last tabular">
                末位：
                <template v-if="item.last_admitted">
                  {{ item.last_admitted.candidate_name }}（{{ item.last_admitted.score }}分 · 志愿{{ item.last_admitted.vol_seq }} · 同分序{{ item.last_admitted.tie_seq }}）
                </template>
                <template v-else>无</template>
              </div>
            </div>
          </div>
        </section>
      </div>

      <section class="surface-card">
        <el-tabs v-model="activeView" @tab-change="handleTabChange">
          <el-tab-pane label="学校总体统计" name="schools">
            <div class="filter-inline">
              <el-input
                v-model="schoolKeyword"
                placeholder="搜高中名称 / 编号"
                clearable
                style="width: 210px"
                @keyup.enter="handleSchoolFilterChange"
                @clear="handleSchoolFilterChange"
              />
              <el-button @click="handleSchoolFilterChange">查询</el-button>
              <el-button @click="resetSchoolFilters">重置</el-button>
            </div>
            <div class="table-wrap" role="region" aria-label="学校总体统计表" tabindex="0">
              <el-table v-loading="loadingSchools" :data="schoolStats" border stripe empty-text="暂无学校总体统计">
                <el-table-column prop="school_code" label="编号" width="80" class-name="mono" />
                <el-table-column prop="school_name" label="高中" min-width="160" />
                <el-table-column label="统招批次" width="96">
                  <template #default="{ row }">第 {{ row.unified_batch }} 批</template>
                </el-table-column>
                <el-table-column prop="total_quota" label="总计划" width="84" align="right" class-name="mono" />
                <el-table-column prop="admitted" label="已录" width="76" align="right" class-name="mono" />
                <el-table-column prop="remain" label="剩余" width="76" align="right" class-name="mono" />
                <el-table-column label="完成率" width="88" align="right" class-name="mono">
                  <template #default="{ row }">{{ row.completion_rate }}%</template>
                </el-table-column>
                <el-table-column label="全校最低分" width="106" align="right" class-name="mono">
                  <template #default="{ row }">{{ row.overall_min_score ?? '无' }}</template>
                </el-table-column>
                <el-table-column label="分批录取（一/二/三/四）" width="168" align="right" class-name="mono">
                  <template #default="{ row }">
                    {{ row.batch1_admitted }} / {{ row.batch2_admitted }} / {{ row.batch3_admitted }} / {{ row.batch4_admitted }}
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="96" fixed="right">
                  <template #default="{ row }">
                    <el-button link type="primary" @click="drillTo({ school_id: row.school_id, school_name: row.school_name })">查看名单</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
            <div class="pagination-row">
              <span class="total-hint tabular">共 {{ schoolTotal }} 所高中</span>
              <el-pagination
                v-model:current-page="schoolPage"
                v-model:page-size="schoolPageSize"
                :total="schoolTotal"
                :page-sizes="[10, 20, 50]"
                layout="sizes, prev, pager, next"
                :pager-count="5"
                @current-change="loadSchools"
                @size-change="handleSchoolFilterChange"
              />
            </div>
          </el-tab-pane>

          <el-tab-pane label="分批/分类计划统计" name="plans" lazy>
            <div class="filter-inline">
              <el-select v-model="planBatchFilter" placeholder="全部批次" clearable style="width: 170px" @change="handlePlanFilterChange">
                <el-option v-for="b in BATCH_OPTIONS" :key="b.value" :label="b.label" :value="b.value" />
              </el-select>
              <el-input
                v-model="planKeyword"
                placeholder="搜高中 / 初中"
                clearable
                style="width: 210px"
                @keyup.enter="handlePlanFilterChange"
                @clear="handlePlanFilterChange"
              />
              <el-button @click="handlePlanFilterChange">查询</el-button>
              <el-button @click="resetPlanFilters">重置</el-button>
            </div>

            <div class="table-wrap" role="region" aria-label="分批分类计划统计表" tabindex="0">
              <el-table v-loading="loadingPlans" :data="planRows" border stripe empty-text="暂无计划统计数据">
                <el-table-column label="批次" width="82">
                  <template #default="{ row }">第 {{ row.batch }} 批</template>
                </el-table-column>
                <el-table-column prop="school_name" label="高中" min-width="140" />
                <el-table-column prop="junior_name" label="所属初中" min-width="140" />
                <el-table-column prop="effective" label="有效名额" width="88" align="right" class-name="mono" />
                <el-table-column prop="admitted" label="已录" width="72" align="right" class-name="mono" />
                <el-table-column prop="remain" label="剩余" width="72" align="right" class-name="mono" />
                <el-table-column label="完成率" width="84" align="right" class-name="mono">
                  <template #default="{ row }">{{ row.completion_rate }}%</template>
                </el-table-column>
                <el-table-column label="最低录取分" width="104" align="right" class-name="mono">
                  <template #default="{ row }">
                    {{ row.min_score !== null && row.min_score !== undefined ? row.min_score : '无' }}
                  </template>
                </el-table-column>
                <el-table-column label="末位考生（总分 / 志愿序 / 同分序）" min-width="220">
                  <template #default="{ row }">
                    <span v-if="row.last_admitted" class="tabular">
                      {{ row.last_admitted.candidate_name }} ·
                      <strong class="mono">{{ row.last_admitted.score }}</strong>分 ·
                      志愿<span class="mono">{{ row.last_admitted.vol_seq }}</span> ·
                      同分序<span class="mono">{{ row.last_admitted.tie_seq }}</span>
                    </span>
                    <span v-else class="muted-text">无</span>
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="96" fixed="right">
                  <template #default="{ row }">
                    <el-button link type="primary" @click="drillTo(row)">查看名单</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
            <div class="pagination-row">
              <span class="total-hint tabular">共 {{ planTotal }} 条计划</span>
              <el-pagination
                v-model:current-page="planPage"
                v-model:page-size="planPageSize"
                :total="planTotal"
                :page-sizes="[10, 20, 50]"
                layout="sizes, prev, pager, next"
                :pager-count="5"
                @current-change="loadPlans"
                @size-change="handlePlanFilterChange"
              />
            </div>
          </el-tab-pane>

          <el-tab-pane label="初中录取汇总" name="juniors" lazy>
            <div class="filter-inline">
              <el-input
                v-model="juniorKeyword"
                placeholder="搜初中名称 / 编号"
                clearable
                style="width: 210px"
                @keyup.enter="handleJuniorFilterChange"
                @clear="handleJuniorFilterChange"
              />
              <el-button @click="handleJuniorFilterChange">查询</el-button>
              <el-button @click="resetJuniorFilters">重置</el-button>
            </div>
            <div class="table-wrap" role="region" aria-label="初中录取汇总表" tabindex="0">
              <el-table v-loading="loadingJuniors" :data="juniorStats" border stripe empty-text="暂无初中汇总统计">
                <el-table-column prop="junior_code" label="编号" width="80" class-name="mono" />
                <el-table-column prop="junior_name" label="生源初中" min-width="180" />
                <el-table-column prop="candidate_count" label="考生数" width="88" align="right" class-name="mono" />
                <el-table-column prop="admitted_count" label="已录" width="80" align="right" class-name="mono" />
                <el-table-column prop="unadmitted_count" :label="completed ? '未录' : '暂未录'" width="80" align="right" class-name="mono" />
                <el-table-column label="录取率" width="90" align="right" class-name="mono">
                  <template #default="{ row }">{{ row.admit_rate }}%</template>
                </el-table-column>
                <el-table-column v-if="hasJuniorBatchBreakdown" label="分批录取（一/二/三/四）" width="168" align="right" class-name="mono">
                  <template #default="{ row }">
                    {{ row.batch1_admitted }} / {{ row.batch2_admitted }} / {{ row.batch3_admitted }} / {{ row.batch4_admitted }}
                  </template>
                </el-table-column>
                <el-table-column v-else label="名额分配（已录/总额）" width="168" align="right" class-name="mono">
                  <template #default="{ row }">
                    {{ row.batch2_admitted_count }} / {{ row.batch2_quota_total }}
                  </template>
                </el-table-column>
                <el-table-column label="操作" width="96" fixed="right">
                  <template #default="{ row }">
                    <el-button link type="primary" @click="drillTo({ junior_id: row.junior_id, junior_name: row.junior_name })">查看名单</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
            <div class="pagination-row">
              <span class="total-hint tabular">共 {{ juniorTotal }} 所初中</span>
              <el-pagination
                v-model:current-page="juniorPage"
                v-model:page-size="juniorPageSize"
                :total="juniorTotal"
                :page-sizes="[10, 20, 50]"
                layout="sizes, prev, pager, next"
                :pager-count="5"
                @current-change="loadJuniors"
                @size-change="handleJuniorFilterChange"
              />
            </div>
          </el-tab-pane>

          <el-tab-pane label="考生结果与轨迹" name="candidates" lazy>
            <div class="filter-inline">
              <el-input
                v-model="candKeyword"
                placeholder="搜考生姓名 / 考生号"
                clearable
                style="width: 190px"
                @keyup.enter="handleCandFilterChange"
                @clear="handleCandFilterChange"
              />
              <el-select
                v-model="candSchoolFilter"
                placeholder="录取高中"
                clearable
                filterable
                remote
                :remote-method="searchHighSchools"
                :loading="loadingSchoolOpts"
                style="width: 175px"
                @change="handleCandFilterChange"
              >
                <el-option v-for="s in highSchools" :key="s.id" :label="s.name" :value="s.id" />
              </el-select>
              <el-select
                v-model="candJuniorFilter"
                placeholder="生源初中"
                clearable
                filterable
                remote
                :remote-method="searchJuniorSchools"
                :loading="loadingJuniorOpts"
                style="width: 175px"
                @change="handleCandFilterChange"
              >
                <el-option v-for="s in juniorSchools" :key="s.id" :label="s.name" :value="s.id" />
              </el-select>
              <el-select
                v-model="candBatchFilter"
                placeholder="录取批次"
                clearable
                style="width: 155px"
                @change="handleCandFilterChange"
              >
                <el-option v-for="b in BATCH_OPTIONS" :key="b.value" :label="b.label" :value="b.value" />
              </el-select>
              <el-select
                v-model="candPlanFilter"
                placeholder="按招生计划筛选"
                clearable
                filterable
                remote
                :remote-method="searchPlanOptions"
                :loading="loadingPlanOpts"
                style="width: 230px"
                @change="handleCandPlanSelect"
              >
                <el-option
                  v-for="p in planOptionList"
                  :key="p.key"
                  :label="p.label"
                  :value="p.key"
                />
              </el-select>
              <el-button @click="handleCandFilterChange">查询</el-button>
              <el-button @click="resetCandFilters">重置</el-button>
            </div>

            <div class="table-wrap" role="region" aria-label="考生录取结果与轨迹表" tabindex="0">
              <el-table
                v-loading="loadingCands"
                :data="candidateRows"
                border
                stripe
                empty-text="无符合条件的考生"
                @row-click="openTrace"
              >
                <el-table-column prop="exam_no" label="考生号" width="120" class-name="mono" />
                <el-table-column prop="name" label="考生姓名" min-width="130" />
                <el-table-column prop="junior_name" label="所属初中" min-width="160" />
                <el-table-column prop="total_score" label="总分" width="84" align="right" class-name="mono" />
                <el-table-column prop="tie_seq" label="同分序" width="80" align="right" class-name="mono" />
                <el-table-column label="录取结果" min-width="190">
                  <template #default="{ row }">
                    <el-tag v-if="row.admitted" size="small" type="success">
                      第{{ row.admit_batch }}批 · {{ row.admit_school_name }}（志愿{{ row.admit_vol_seq }}）
                    </el-tag>
                    <el-tag v-else size="small" :type="reasonTagType(row.reason_code)">
                      {{ completed ? '未录' : '暂未录' }} · {{ reasonText(row.reason_code) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="投档轨迹" width="104" fixed="right">
                  <template #default="{ row }">
                    <el-button link type="primary" @click.stop="openTrace(row)">查看轨迹</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>

            <div class="pagination-row">
              <span class="total-hint tabular">共 {{ candTotal }} 名考生</span>
              <el-pagination
                v-model:current-page="candPage"
                v-model:page-size="candPageSize"
                :total="candTotal"
                :page-sizes="[10, 20, 50]"
                layout="sizes, prev, pager, next"
                :pager-count="5"
                @current-change="loadCandidates"
                @size-change="handleCandFilterChange"
              />
            </div>
          </el-tab-pane>

          <el-tab-pane label="名额分配倒挂" name="inversions" lazy>
            <div class="filter-inline">
              <el-input
                v-model="inversionKeyword"
                placeholder="搜高中 / 初中"
                clearable
                style="width: 210px"
                @keyup.enter="handleInversionFilterChange"
                @clear="handleInversionFilterChange"
              />
              <el-button @click="handleInversionFilterChange">查询</el-button>
              <el-button @click="resetInversionFilters">重置</el-button>
            </div>
            <div class="table-wrap" role="region" aria-label="名额分配倒挂清单" tabindex="0">
              <el-table
                v-loading="loadingInversions"
                :data="inversions"
                border
                stripe
                empty-text="当前运行未出现第二批名额分配最低分高于同校第三批统招最低分的倒挂情况"
              >
                <el-table-column prop="school_name" label="高中" min-width="170" />
                <el-table-column prop="junior_name" label="所属初中" min-width="180" />
                <el-table-column prop="quota_min_score" label="名额分配最低分" width="140" align="right" class-name="mono" />
                <el-table-column prop="unified_min_score" label="第三批统招最低分" width="150" align="right" class-name="mono" />
                <el-table-column label="倒挂分差" width="110" align="right" class-name="mono">
                  <template #default="{ row }">
                    <el-tag size="small" type="warning">+{{ row.diff }}</el-tag>
                  </template>
                </el-table-column>
              </el-table>
            </div>
            <div class="pagination-row">
              <span class="total-hint tabular">共 {{ inversionTotal }} 条倒挂记录</span>
              <el-pagination
                v-model:current-page="inversionPage"
                v-model:page-size="inversionPageSize"
                :total="inversionTotal"
                :page-sizes="[10, 20, 50]"
                layout="sizes, prev, pager, next"
                :pager-count="5"
                @current-change="loadInversions"
                @size-change="handleInversionFilterChange"
              />
            </div>
          </el-tab-pane>
        </el-tabs>
      </section>
    </template>

    <el-drawer
      :model-value="drawerVisible"
      title="考生投档轨迹"
      size="min(580px, 100vw)"
      @update:model-value="closeTrace"
    >
      <el-skeleton v-if="loadingTrace" :rows="5" animated />
      <el-empty v-else-if="traceError" :description="traceError">
        <el-button type="primary" @click="closeTrace">返回考生查询</el-button>
      </el-empty>
      <template v-else-if="traceData">
        <div class="trace-header">
          <div class="trace-name">
            {{ traceData.candidate.name }} · {{ traceData.candidate.total_score }} 分
            <span class="trace-meta">{{ traceData.candidate.exam_no }}</span>
          </div>
          <div class="trace-meta">
            {{ traceData.candidate.junior_name }} · 同分序 {{ traceData.candidate.tie_seq }} · 模拟 #{{ selectedRunId }}
          </div>
          <h3 v-if="traceData.admission" class="outcome is-admitted">
            第 {{ traceData.admission.batch }} 批第 {{ traceData.admission.vol_seq }} 志愿被{{ traceData.admission.school_name }}录取
          </h3>
          <h3 v-else class="outcome">{{ completed ? '四个批次结束，未录取' : '截至第 ' + finishedBatch + ' 批，暂未录取' }}</h3>
          <p class="outcome-note">{{ traceSummary }}</p>
          <el-button
            v-if="completed"
            type="primary"
            @click="router.push({ path: '/cases', query: { run: selectedRunId, candidate: traceData.candidate.id } })"
          >
            调整志愿再试
          </el-button>
          <el-button v-else type="primary" @click="router.push('/run')">继续第 {{ finishedBatch + 1 }} 批</el-button>
        </div>
        <h3 class="drawer-sub">投档过程</h3>
        <ol v-if="traceSteps.length" class="timeline">
          <li v-for="step in traceSteps" :key="step.step_seq" :class="{ admitted: step.action === 'ADMIT' }">
            <strong>
              {{ step.batch ? '第 ' + step.batch + ' 批' : '控制线校验' }}
              <template v-if="step.vol_seq"> · 第 {{ step.vol_seq }} 志愿</template>
              <template v-if="step.school_id"> · {{ step.school_name }}</template>
            </strong>
            <p>{{ step.explanation }}</p>
            <span class="trace-meta">
              步骤 {{ step.step_seq }}
              <template v-if="step.band_idx"> · 第 {{ step.band_idx }} 梯度</template>
              <template v-if="step.school_id && step.remain_before != null"> · 名额 {{ step.remain_before }} → {{ step.remain_after }}</template>
            </span>
          </li>
        </ol>
        <p v-else class="trace-meta">这次模拟还没有该考生的投档记录。</p>

        <h3 class="drawer-sub">已填报志愿</h3>
        <el-table :data="traceData.volunteers || []" border size="small" empty-text="未填报志愿">
          <el-table-column label="批次" width="84">
            <template #default="{ row }">第 {{ row.batch }} 批</template>
          </el-table-column>
          <el-table-column prop="seq" label="志愿序" width="80" align="right" class-name="mono" />
          <el-table-column prop="school_name" label="目标高中" />
        </el-table>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { buildGradientBands } from '@/utils/bands'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts/core'
import { BarChart, LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent, MarkLineComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { api } from '@/api/client'
import { BATCH_OPTIONS, reasonText, reasonTagType } from '@/constants/reasons'
import { useAppStore } from '@/stores/app'

echarts.use([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, CanvasRenderer])

const appStore = useAppStore()
const router = useRouter()
const route = useRoute()
const selectedRun = computed(() => appStore.runs.find((r) => r.id === selectedRunId.value))
const finishedBatch = computed(() => selectedRun.value?.mode === 'FULL' ? 4 : Number(selectedRun.value?.target_batch || 0))
const completed = computed(() => finishedBatch.value === 4 && runSucceeded(selectedRun.value))
const ready = ref(false)
const emptyMessage = computed(() => loadError.value || '还没有模拟结果。可以从首页选择案例，或开始一次模拟。')
const searchTerm = ref('')
const searching = ref(false)
const matches = ref(null)
const examples = ref([])
const searchMessage = ref('')
const suggestions = computed(() => matches.value ?? examples.value)

let pageRequest = 0
let searchRequest = 0
let schoolRequest = 0
let planRequest = 0
let juniorRequest = 0
let inversionRequest = 0
let listRequest = 0
let traceRequest = 0

const selectedRunId = ref(null)
const loading = ref(true)
const loadingSchools = ref(false)
const loadingPlans = ref(false)
const loadingJuniors = ref(false)
const loadingInversions = ref(false)
const loadingCands = ref(false)
const loadingTrace = ref(false)
const loadingSchoolOpts = ref(false)
const loadingJuniorOpts = ref(false)
const loadingPlanOpts = ref(false)
const loadError = ref('')
const activeView = ref('schools')
const loadedTabs = ref(new Set())

const runRuleParams = ref(null)
const overview = ref({ total_quota: 0, total_effective: 0, total_admitted: 0, completion_rate: 0, unadmitted_count: 0 })

const schoolStats = ref([])
const schoolKeyword = ref('')
const schoolPage = ref(1)
const schoolPageSize = ref(20)
const schoolTotal = ref(0)

const planRows = ref([])
const planBatchFilter = ref(null)
const planKeyword = ref('')
const planPage = ref(1)
const planPageSize = ref(20)
const planTotal = ref(0)

const juniorStats = ref([])
const juniorKeyword = ref('')
const juniorPage = ref(1)
const juniorPageSize = ref(20)
const juniorTotal = ref(0)
const hasJuniorBatchBreakdown = computed(() => juniorStats.value.some((r) => r.batch1_admitted !== null))

const inversions = ref([])
const inversionKeyword = ref('')
const inversionPage = ref(1)
const inversionPageSize = ref(20)
const inversionTotal = ref(0)

const candidateRows = ref([])
const highSchools = ref([])
const juniorSchools = ref([])
const planOptionList = ref([])
const selectedPlanMeta = ref(null)

const candKeyword = ref('')
const candSchoolFilter = ref(null)
const candJuniorFilter = ref(null)
const candBatchFilter = ref(null)
const candPlanFilter = ref('')
const candPage = ref(1)
const candPageSize = ref(20)
const candTotal = ref(0)

const drawerVisible = ref(false)
const traceData = ref(null)
const traceError = ref('')
const planLastAdmittedMap = ref({})

const scoreChartRef = ref(null)
const batchChartRef = ref(null)
const scoreDistributionRows = ref([])
const batchSummaryRows = ref([])
let scoreChart = null
let batchChart = null
let chartResizeObserver = null
let lastScoreNarrow = null
let lastBatchNarrow = null
const BATCH_NAMES = {
  1: '第1批 · 自主招生',
  2: '第2批 · 名额分配',
  3: '第3批 · 示范高中统招',
  4: '第4批 · 公办高中统招'
}

const fmtNum = (val) => Number(val ?? 0).toLocaleString('zh-CN')
const batchShortName = (batch) => BATCH_NAMES[batch] || `第${batch}批`

const scoreChartSummary = computed(() => {
  const rows = scoreDistributionRows.value
  if (!rows.length) return ''
  const total = rows.reduce((s, d) => s + Number(d.total ?? 0), 0)
  const admitted = rows.reduce((s, d) => s + Number(d.admitted ?? 0), 0)
  const unadmitted = Math.max(total - admitted, 0)
  const rate = total ? ((admitted / total) * 100).toFixed(1) : '0.0'
  return `考生 ${fmtNum(total)} · 已录 ${fmtNum(admitted)} · 未录 ${fmtNum(unadmitted)} · 录取率 ${rate}%`
})

const batchChartSummary = computed(() => {
  const rows = batchSummaryRows.value
  if (!rows.length) return ''
  const initial = rows.reduce((s, b) => s + Number(b.initial ?? b.effective ?? 0), 0)
  const transferred = rows.reduce((s, b) => s + Number(b.transferred_in ?? 0), 0)
  const admitted = rows.reduce((s, b) => s + Number(b.admitted ?? 0), 0)
  const remain = rows.reduce((s, b) => s + Number(b.remain ?? 0), 0)
  return `初始计划 ${fmtNum(initial)} · 结转 ${fmtNum(transferred)} · 已录 ${fmtNum(admitted)} · 剩余 ${fmtNum(remain)}`
})

function runSucceeded(run) {
  return ['SUCCESS', 'COMPLETED'].includes(run?.status)
}

function recordLabel(run) {
  const scope = run.mode === 'FULL' ? '完整投档' : `至第 ${run.target_batch} 批`
  const state = runSucceeded(run) ? scope : run.status === 'FAILED' ? '校验失败' : '进行中'
  return `${run.is_example ? '案例' : '模拟'} #${run.id} · ${state}`
}

function planOptionItem(p) {
  return {
    key: `${p.plan_scope}:${p.ref_plan_id}`,
    label: `第${p.batch}批 · ${p.school_name}${p.junior_id ? ` (${p.junior_name})` : ''}`,
    meta: p
  }
}

function planMetricKey(batch, schoolId, juniorId) {
  return `${batch}:${schoolId}:${batch === 2 ? (juniorId ?? '') : ''}`
}

function explainStep(step) {
  if (step.action === 'ADMIT') return '符合录取条件，获得该校名额，后续志愿不再参与投档。'
  if (step.reason_code === 'BELOW_L' && runRuleParams.value?.line_min != null) {
    return `总分 ${traceData.value.candidate.total_score} 分，低于最低控制线 ${runRuleParams.value.line_min} 分，无法参与录取。`
  }
  if (step.reason_code === 'QUOTA_FULL') {
    const juniorId = step.junior_id ?? traceData.value.candidate.junior_id
    const last = planLastAdmittedMap.value[planMetricKey(step.batch, step.school_id, juniorId)]
    if (!last) return '轮到该志愿时，计划名额已用完。'
    const params = runRuleParams.value
    const band = params && buildGradientBands(params.line_g1, params.line_delta, params.line_min)
      .find((b) => b.idx === step.band_idx)
    const earlierChoice = band && last.score >= band.min && last.score < band.max && last.vol_seq < step.vol_seq
    const rule = earlierChoice ? '同一梯度先处理靠前的志愿。' : ''
    return `${rule}最后一个名额已由${last.candidate_name}（${last.score} 分，第 ${last.vol_seq} 志愿）获得。`
  }
  return reasonText(step.reason_code)
}

const traceSteps = computed(() => (traceData.value?.logs || []).map((step) => ({
  ...step, explanation: explainStep(step)
})))

const traceSummary = computed(() => {
  const { admission, volunteers, logs } = traceData.value
  if (admission) return '录取后退出本批次及后续批次。'
  if (logs.some((l) => l.reason_code === 'BELOW_L')) return '总分低于全市最低控制线。'
  if (!volunteers.length) return '该考生没有填报志愿。'
  const pending = volunteers.find((v) => v.batch > finishedBatch.value)
  if (pending) return `第 ${pending.batch} 批志愿还没开始投档。`
  if (logs.length && logs.every((l) => l.reason_code === 'QUOTA_FULL')) {
    const last = volunteers.at(-1).batch
    return '轮到已填报的志愿时，名额均已用完。' + (last < 4 ? `第 ${last} 批之后没有填报志愿。` : '')
  }
  return [...new Set(logs.map((l) => l.reason_code && reasonText(l.reason_code)).filter(Boolean))].join('、') || '没有找到这些志愿的投档记录。'
})

function formatBandAxisLabel(rawBand, shareText, narrow) {
  const text = String(rawBand ?? '')
  const match = text.match(/^(.+?)\s*\((.+)\)$/)
  const title = (match ? match[1] : text).trim()
  const range = match ? match[2].replace(/>=/g, '≥').replace(/<=/g, '≤').replace(/-/g, '–') : ''
  if (narrow) {
    const shortTitle = title.replace('梯度', '档').replace('控制线', 'L')
    return range ? `${shortTitle}\n${range}` : shortTitle
  }
  return [title, range, shareText].filter(Boolean).join('\n')
}

function handleResize() {
  const scoreNarrow = (scoreChartRef.value?.clientWidth || window.innerWidth) < 680
  const batchNarrow = (batchChartRef.value?.clientWidth || window.innerWidth) < 680
  if (
    ready.value &&
    ((lastScoreNarrow !== null && scoreNarrow !== lastScoreNarrow) ||
      (lastBatchNarrow !== null && batchNarrow !== lastBatchNarrow))
  ) {
    renderCharts(scoreDistributionRows.value, batchSummaryRows.value, runRuleParams.value)
  }
  scoreChart?.resize()
  batchChart?.resize()
}

function ensureChartObserver() {
  if (typeof ResizeObserver === 'undefined') return
  if (!chartResizeObserver) {
    chartResizeObserver = new ResizeObserver(() => handleResize())
  }
  chartResizeObserver.disconnect()
  if (scoreChartRef.value) chartResizeObserver.observe(scoreChartRef.value)
  if (batchChartRef.value) chartResizeObserver.observe(batchChartRef.value)
}

function barValuesWithHiddenZero(values) {
  return values.map((v) => (v === 0 ? { value: 0, itemStyle: { opacity: 0 } } : v))
}

function niceAxisMax(val) {
  if (!val || val <= 0) return 1
  const raw = val * 1.28
  if (raw <= 10) return Math.ceil(raw)
  const mag = 10 ** Math.floor(Math.log10(raw))
  return Math.ceil(raw / mag) * mag
}

function renderCharts(scoreDist, batchSum, rp) {
  if (scoreChartRef.value) {
    if (!scoreChart) scoreChart = echarts.init(scoreChartRef.value)
    const narrow = (scoreChartRef.value.clientWidth || window.innerWidth) < 680
    lastScoreNarrow = narrow
    const totals = scoreDist.map((d) => Number(d.total ?? 0))
    const admittedList = scoreDist.map((d) => Number(d.admitted ?? 0))
    const unadmittedList = scoreDist.map((d, i) => Math.max(totals[i] - admittedList[i], 0))
    const rates = scoreDist.map((_, i) => (totals[i] > 0 ? Number(((admittedList[i] / totals[i]) * 100).toFixed(1)) : 0))
    const grandTotal = totals.reduce((s, v) => s + v, 0)
    const shares = totals.map((v) => (grandTotal > 0 ? ((v / grandTotal) * 100).toFixed(1) : '0.0'))

    const markLines = []
    if (scoreDist.length > 0 && rp?.line_g1 !== undefined && rp?.line_g1 !== null) {
      markLines.push({
        xAxis: 0,
        name: `G1 (${rp.line_g1})`,
        lineStyle: { color: '#2359ca', type: 'dashed', width: 1.5 },
        label: {
          formatter: `G1 ≥${rp.line_g1}`,
          position: 'end',
          align: 'left',
          distance: narrow ? 4 : 10,
          offset: narrow ? [6, 0] : [0, 0],
          color: '#2359ca',
          backgroundColor: '#eff6ff',
          borderRadius: 4,
          padding: [2, 6],
          fontSize: narrow ? 10 : 11
        }
      })
    }
    if (scoreDist.length > 1 && rp?.line_min !== undefined && rp?.line_min !== null) {
      markLines.push({
        xAxis: scoreDist.length - 1,
        name: `L (${rp.line_min})`,
        lineStyle: { color: '#dc2626', type: 'dashed', width: 1.5 },
        label: {
          formatter: `低于 L (${rp.line_min})`,
          position: 'end',
          align: 'right',
          distance: narrow ? 4 : 10,
          color: '#b91c1c',
          backgroundColor: '#fef2f2',
          borderRadius: 4,
          padding: [2, 6],
          fontSize: narrow ? 10 : 11
        }
      })
    }

    scoreChart.setOption({
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params) => {
          const idx = params?.[0]?.dataIndex ?? 0
          const row = scoreDist[idx]
          if (!row) return ''
          return [
            `<strong>${row.band}</strong>`,
            `分段总人数：${fmtNum(totals[idx])}（占全体 ${shares[idx]}%）`,
            `已录取人数：${fmtNum(admittedList[idx])}`,
            `未录取人数：${fmtNum(unadmittedList[idx])}`,
            `梯度录取率：${rates[idx]}%`
          ].join('<br/>')
        }
      },
      legend: {
        data: ['分段总人数', '已录取人数', '未录取人数', '录取率(%)'],
        top: 0,
        itemWidth: narrow ? 12 : 20,
        itemHeight: narrow ? 8 : 12,
        itemGap: narrow ? 8 : 14,
        textStyle: { fontSize: narrow ? 11 : 12 }
      },
      grid: { left: narrow ? 48 : 74, right: narrow ? 44 : 58, top: narrow ? 104 : 84, bottom: narrow ? 68 : 68 },
      xAxis: {
        type: 'category',
        data: scoreDist.map((d, i) => formatBandAxisLabel(d.band, `占比 ${shares[i]}%`, narrow)),
        axisLabel: { fontSize: narrow ? 10 : 12, lineHeight: narrow ? 13 : 16, interval: 0, rotate: narrow ? 35 : 0 }
      },
      yAxis: [
        {
          type: 'value',
          name: '人数',
          nameGap: narrow ? 22 : 14,
          minInterval: 1,
          max: (val) => niceAxisMax(val.max),
          axisLabel: { fontSize: narrow ? 10 : 12, formatter: (v) => fmtNum(v) }
        },
        {
          type: 'value',
          name: narrow ? '%' : '录取率(%)',
          nameGap: narrow ? 22 : 14,
          min: 0,
          max: 100,
          interval: 20,
          splitLine: { show: false },
          axisLabel: { fontSize: narrow ? 10 : 12, formatter: '{value}%' }
        }
      ],
      series: [
        {
          name: '分段总人数',
          type: 'bar',
          barMaxWidth: 34,
          barGap: '16%',
          z: 2,
          data: totals,
          itemStyle: { color: '#94A3B8', borderRadius: [4, 4, 0, 0] },
          label: {
            show: !narrow,
            position: 'top',
            fontSize: 11,
            color: '#475569',
            backgroundColor: 'rgba(255,255,255,0.85)',
            borderRadius: 2,
            padding: [0, 2],
            formatter: (p) => (p.value > 0 ? fmtNum(p.value) : '')
          },
          markLine: { symbol: ['none', 'none'], silent: true, z: 1, data: markLines }
        },
        {
          name: '已录取人数',
          type: 'bar',
          barMaxWidth: 34,
          z: 2,
          data: admittedList,
          itemStyle: { color: '#2359ca', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#1e3a8a', formatter: (p) => (p.value > 0 ? fmtNum(p.value) : '') }
        },
        {
          name: '未录取人数',
          type: 'bar',
          barMaxWidth: 34,
          z: 2,
          data: unadmittedList,
          itemStyle: { color: '#d97706', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#b45309', formatter: (p) => (p.value > 0 ? fmtNum(p.value) : '') }
        },
        {
          name: '录取率(%)',
          type: 'line',
          yAxisIndex: 1,
          z: 4,
          data: rates,
          symbol: 'circle',
          symbolSize: narrow ? 6 : 8,
          lineStyle: { color: '#047857', width: 2.5 },
          itemStyle: { color: '#047857' },
          label: {
            show: !narrow,
            position: 'top',
            distance: 8,
            fontSize: 11,
            fontWeight: 600,
            color: '#047857',
            backgroundColor: 'rgba(255,255,255,0.92)',
            borderRadius: 3,
            padding: [1, 4],
            formatter: '{c}%'
          }
        }
      ]
    }, true)
  }

  if (batchChartRef.value) {
    if (!batchChart) batchChart = echarts.init(batchChartRef.value)
    const narrow = (batchChartRef.value.clientWidth || window.innerWidth) < 680
    lastBatchNarrow = narrow
    const initialList = batchSum.map((b) => Number(b.initial ?? b.effective ?? 0))
    const inList = batchSum.map((b) => Number(b.transferred_in ?? 0))
    const effectiveList = batchSum.map((b) => Number(b.effective ?? 0))
    const admittedList = batchSum.map((b) => Number(b.admitted ?? 0))
    const outList = batchSum.map((b) => Number(b.transferred_out ?? 0))
    const remainList = batchSum.map((b) => Number(b.remain ?? 0))
    const rateList = batchSum.map((b) => Number(b.rate ?? 0))
    const showZero = (p) => fmtNum(p.value)
    const hideZero = (p) => (p.value > 0 ? fmtNum(p.value) : '')

    batchChart.setOption({
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params) => {
          const idx = params?.[0]?.dataIndex ?? 0
          const row = batchSum[idx]
          if (!row) return ''
          const last = row.last_admitted
          const lastText = last
            ? `${last.candidate_name}（${last.score}分 · 志愿${last.vol_seq} · 同分序${last.tie_seq}）`
            : '无'
          return [
            `<strong>${batchShortName(row.batch)}</strong>`,
            `初始名额：${fmtNum(initialList[idx])}`,
            `结转转入：${fmtNum(inList[idx])}`,
            `有效名额：${fmtNum(effectiveList[idx])}`,
            `已录取：${fmtNum(admittedList[idx])}`,
            `结转转出：${fmtNum(outList[idx])}`,
            `剩余名额：${fmtNum(remainList[idx])}`,
            `计划完成率：${rateList[idx]}%`,
            `最低录取分：${row.min_score ?? '无'}`,
            `末位考生：${lastText}`
          ].join('<br/>')
        }
      },
      legend: {
        data: ['初始名额', '结转转入', '有效名额', '已录取', '结转转出', '剩余名额', '完成率(%)'],
        top: 0,
        itemWidth: narrow ? 12 : 20,
        itemHeight: narrow ? 8 : 12,
        itemGap: narrow ? 8 : 14,
        textStyle: { fontSize: narrow ? 11 : 12 }
      },
      grid: { left: narrow ? 48 : 76, right: narrow ? 44 : 58, top: narrow ? 112 : 76, bottom: narrow ? 52 : 58 },
      xAxis: {
        type: 'category',
        data: batchSum.map((b) => {
          const minText = b.min_score != null ? `最低 ${b.min_score}` : '无录取'
          return narrow ? `第${b.batch}批\n${minText}` : `${batchShortName(b.batch)}\n最低分 ${b.min_score ?? '无'}`
        }),
        axisLabel: { fontSize: narrow ? 11 : 12, lineHeight: narrow ? 15 : 17, interval: 0 }
      },
      yAxis: [
        {
          type: 'value',
          name: narrow ? '名额' : '名额 / 人数',
          nameGap: narrow ? 16 : 14,
          minInterval: 1,
          max: (val) => niceAxisMax(val.max),
          axisLabel: { fontSize: narrow ? 10 : 12, formatter: (v) => fmtNum(v) }
        },
        {
          type: 'value',
          name: narrow ? '%' : '完成率(%)',
          nameGap: narrow ? 16 : 14,
          min: 0,
          max: 100,
          interval: 20,
          splitLine: { show: false },
          axisLabel: { fontSize: narrow ? 10 : 12, formatter: '{value}%' }
        }
      ],
      series: [
        {
          name: '初始名额',
          type: 'bar',
          barMaxWidth: 32,
          barGap: '26%',
          data: initialList,
          itemStyle: { color: '#94A3B8', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#475569', formatter: showZero }
        },
        {
          name: '结转转入',
          type: 'bar',
          barMaxWidth: 32,
          barMinHeight: 3,
          data: barValuesWithHiddenZero(inList),
          itemStyle: { color: '#0ea5e9', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#0369a1', formatter: hideZero }
        },
        {
          name: '有效名额',
          type: 'bar',
          barMaxWidth: 32,
          data: effectiveList,
          itemStyle: { color: '#60a5fa', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#1d4ed8', formatter: showZero }
        },
        {
          name: '已录取',
          type: 'bar',
          barMaxWidth: 32,
          data: admittedList,
          itemStyle: { color: '#2359ca', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#1e3a8a', formatter: showZero }
        },
        {
          name: '结转转出',
          type: 'bar',
          barMaxWidth: 32,
          barMinHeight: 3,
          data: barValuesWithHiddenZero(outList),
          itemStyle: { color: '#d97706', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#b45309', formatter: hideZero }
        },
        {
          name: '剩余名额',
          type: 'bar',
          barMaxWidth: 32,
          barMinHeight: 3,
          data: barValuesWithHiddenZero(remainList),
          itemStyle: { color: '#dc2626', borderRadius: [4, 4, 0, 0] },
          label: { show: !narrow, position: 'top', fontSize: 11, color: '#b91c1c', formatter: hideZero }
        },
        {
          name: '完成率(%)',
          type: 'line',
          yAxisIndex: 1,
          z: 4,
          data: rateList,
          symbol: 'circle',
          symbolSize: narrow ? 6 : 8,
          lineStyle: { color: '#047857', width: 2.5 },
          itemStyle: { color: '#047857' },
          label: {
            show: true,
            position: 'top',
            distance: narrow ? 6 : 8,
            fontSize: narrow ? 10 : 11,
            fontWeight: 600,
            color: '#047857',
            backgroundColor: 'rgba(255,255,255,0.92)',
            borderRadius: 3,
            padding: [1, 4],
            formatter: '{c}%'
          }
        }
      ]
    }, true)
  }
  ensureChartObserver()
}

function clearSearch() {
  searchRequest++
  searching.value = false
  matches.value = null
  searchMessage.value = ''
}

async function findCandidate() {
  const keyword = searchTerm.value.trim()
  clearSearch()
  if (!keyword) {
    searchMessage.value = '请输入姓名或考生号，也可以直接选择下方考生。'
    return
  }
  const request = searchRequest
  searching.value = true
  try {
    const { items, total } = await api.getCandidateResults(selectedRunId.value, { keyword, page: 1, page_size: 6 })
    if (request !== searchRequest) return
    if (total === 1) {
      openTrace(items[0])
      return
    }
    matches.value = items || []
    if (!total) searchMessage.value = '本次模拟没有匹配的考生，请检查姓名或考生号。'
    if (total > items.length) searchMessage.value = `共 ${total} 人，显示前 ${items.length} 人。可输入完整考生号。`
  } catch {
    if (request === searchRequest) searchMessage.value = '查询失败，请重试。'
  } finally {
    if (request === searchRequest) searching.value = false
  }
}

async function loadSchools() {
  if (!selectedRunId.value) return
  const request = ++schoolRequest
  loadingSchools.value = true
  try {
    const res = await api.getSchoolResults(selectedRunId.value, {
      keyword: schoolKeyword.value.trim() || undefined,
      include_allocations: false,
      page: schoolPage.value,
      page_size: schoolPageSize.value
    })
    if (request !== schoolRequest) return
    schoolStats.value = res.items || []
    schoolTotal.value = res.total ?? schoolStats.value.length
    loadedTabs.value.add('schools')
    if (!highSchools.value.length && schoolStats.value.length) {
      highSchools.value = schoolStats.value.map((s) => ({ id: s.school_id, name: s.school_name }))
    }
  } catch (err) {
    if (request !== schoolRequest) return
    schoolStats.value = []
    schoolTotal.value = 0
    ElMessage.error(err.message || '加载学校统计失败')
  } finally {
    if (request === schoolRequest) loadingSchools.value = false
  }
}

function handleSchoolFilterChange() {
  schoolPage.value = 1
  loadSchools()
}

function resetSchoolFilters() {
  schoolKeyword.value = ''
  schoolPage.value = 1
  loadSchools()
}

async function loadPlans() {
  if (!selectedRunId.value) return
  const request = ++planRequest
  loadingPlans.value = true
  try {
    const res = await api.getPlanItems(selectedRunId.value, {
      batch: planBatchFilter.value || undefined,
      keyword: planKeyword.value.trim() || undefined,
      page: planPage.value,
      page_size: planPageSize.value
    })
    if (request !== planRequest) return
    planRows.value = res.items || []
    planTotal.value = res.total ?? planRows.value.length
    loadedTabs.value.add('plans')
  } catch (err) {
    if (request !== planRequest) return
    planRows.value = []
    planTotal.value = 0
    ElMessage.error(err.message || '加载计划统计失败')
  } finally {
    if (request === planRequest) loadingPlans.value = false
  }
}

function handlePlanFilterChange() {
  planPage.value = 1
  loadPlans()
}

function resetPlanFilters() {
  planBatchFilter.value = null
  planKeyword.value = ''
  planPage.value = 1
  loadPlans()
}

async function loadJuniors() {
  if (!selectedRunId.value) return
  const request = ++juniorRequest
  loadingJuniors.value = true
  try {
    const res = await api.getJuniorResults(selectedRunId.value, {
      keyword: juniorKeyword.value.trim() || undefined,
      page: juniorPage.value,
      page_size: juniorPageSize.value
    })
    if (request !== juniorRequest) return
    juniorStats.value = res.items || []
    juniorTotal.value = res.total ?? juniorStats.value.length
    loadedTabs.value.add('juniors')
    if (!juniorSchools.value.length && juniorStats.value.length) {
      juniorSchools.value = juniorStats.value.map((s) => ({ id: s.junior_id, name: s.junior_name }))
    }
  } catch (err) {
    if (request !== juniorRequest) return
    juniorStats.value = []
    juniorTotal.value = 0
    ElMessage.error(err.message || '加载初中统计失败')
  } finally {
    if (request === juniorRequest) loadingJuniors.value = false
  }
}

function handleJuniorFilterChange() {
  juniorPage.value = 1
  loadJuniors()
}

function resetJuniorFilters() {
  juniorKeyword.value = ''
  juniorPage.value = 1
  loadJuniors()
}

async function loadInversions() {
  if (!selectedRunId.value) return
  const request = ++inversionRequest
  loadingInversions.value = true
  try {
    const res = await api.getInversions(selectedRunId.value, {
      keyword: inversionKeyword.value.trim() || undefined,
      page: inversionPage.value,
      page_size: inversionPageSize.value
    })
    if (request !== inversionRequest) return
    inversions.value = res.items || []
    inversionTotal.value = res.total ?? inversions.value.length
    loadedTabs.value.add('inversions')
  } catch (err) {
    if (request !== inversionRequest) return
    inversions.value = []
    inversionTotal.value = 0
    ElMessage.error(err.message || '加载倒挂记录失败')
  } finally {
    if (request === inversionRequest) loadingInversions.value = false
  }
}

function handleInversionFilterChange() {
  inversionPage.value = 1
  loadInversions()
}

function resetInversionFilters() {
  inversionKeyword.value = ''
  inversionPage.value = 1
  loadInversions()
}

async function searchHighSchools(query = '') {
  if (!selectedRunId.value) return
  loadingSchoolOpts.value = true
  try {
    const res = await api.getSchoolResults(selectedRunId.value, {
      keyword: query.trim() || undefined,
      include_allocations: false,
      page: 1,
      page_size: 50
    })
    const mapped = (res.items || []).map((s) => ({ id: s.school_id, name: s.school_name }))
    if (candSchoolFilter.value && !mapped.some((s) => s.id === candSchoolFilter.value)) {
      const existing = highSchools.value.find((s) => s.id === candSchoolFilter.value)
      if (existing) mapped.unshift(existing)
    }
    highSchools.value = mapped
  } catch {
    // Keep existing options.
  } finally {
    loadingSchoolOpts.value = false
  }
}

async function searchJuniorSchools(query = '') {
  if (!selectedRunId.value) return
  loadingJuniorOpts.value = true
  try {
    const res = await api.getJuniorResults(selectedRunId.value, {
      keyword: query.trim() || undefined,
      page: 1,
      page_size: 50
    })
    const mapped = (res.items || []).map((s) => ({ id: s.junior_id, name: s.junior_name }))
    if (candJuniorFilter.value && !mapped.some((s) => s.id === candJuniorFilter.value)) {
      const existing = juniorSchools.value.find((s) => s.id === candJuniorFilter.value)
      if (existing) mapped.unshift(existing)
    }
    juniorSchools.value = mapped
  } catch {
    // Keep existing options.
  } finally {
    loadingJuniorOpts.value = false
  }
}

async function searchPlanOptions(query = '') {
  if (!selectedRunId.value) return
  loadingPlanOpts.value = true
  try {
    const res = await api.getPlanItems(selectedRunId.value, {
      keyword: query.trim() || undefined,
      page: 1,
      page_size: 30
    })
    const mapped = (res.items || []).map(planOptionItem)
    if (selectedPlanMeta.value) {
      const selectedOpt = planOptionItem(selectedPlanMeta.value)
      if (!mapped.some((o) => o.key === selectedOpt.key)) mapped.unshift(selectedOpt)
    }
    planOptionList.value = mapped
  } catch {
    // Keep existing options.
  } finally {
    loadingPlanOpts.value = false
  }
}

function handleCandPlanSelect(val) {
  selectedPlanMeta.value = planOptionList.value.find((o) => o.key === val)?.meta || null
  handleCandFilterChange()
}

async function loadCandidates() {
  if (!selectedRunId.value) return
  const request = ++listRequest
  loadingCands.value = true
  try {
    const params = {
      keyword: candKeyword.value.trim() || undefined,
      school_id: candSchoolFilter.value || undefined,
      junior_id: candJuniorFilter.value || undefined,
      batch: candBatchFilter.value || undefined,
      page: candPage.value,
      page_size: candPageSize.value
    }
    if (candPlanFilter.value && selectedPlanMeta.value) {
      const matched = selectedPlanMeta.value
      params.plan_scope = matched.plan_scope
      params.ref_plan_id = matched.ref_plan_id
      params.plan_id = matched.plan_id ?? matched.ref_plan_id
      if (matched.junior_id != null) params.plan_junior_id = matched.junior_id
    }
    const res = await api.getCandidateResults(selectedRunId.value, params)
    if (request !== listRequest) return
    candidateRows.value = res.items || []
    candTotal.value = res.total ?? candidateRows.value.length
    loadedTabs.value.add('candidates')
  } catch (err) {
    if (request !== listRequest) return
    candidateRows.value = []
    candTotal.value = 0
    ElMessage.error(err.message || '加载考生结果失败')
  } finally {
    if (request === listRequest) loadingCands.value = false
  }
}

function handleCandFilterChange() {
  candPage.value = 1
  loadCandidates()
}

function clearFilters() {
  candKeyword.value = ''
  candSchoolFilter.value = null
  candJuniorFilter.value = null
  candBatchFilter.value = null
  candPlanFilter.value = ''
  selectedPlanMeta.value = null
  candPage.value = 1
}

function resetCandFilters() {
  clearFilters()
  loadCandidates()
}

function ensureCandidateTabOptions() {
  if (!highSchools.value.length) searchHighSchools()
  if (!juniorSchools.value.length) searchJuniorSchools()
  if (!planOptionList.value.length) searchPlanOptions()
}

function handleTabChange(name) {
  if (!selectedRunId.value) return
  if (name === 'schools' && !loadedTabs.value.has('schools')) loadSchools()
  else if (name === 'plans' && !loadedTabs.value.has('plans')) loadPlans()
  else if (name === 'juniors' && !loadedTabs.value.has('juniors')) loadJuniors()
  else if (name === 'inversions' && !loadedTabs.value.has('inversions')) loadInversions()
  else if (name === 'candidates') {
    ensureCandidateTabOptions()
    if (!loadedTabs.value.has('candidates')) loadCandidates()
  }
}

function drillTo(row) {
  const { school_id, school_name, junior_id, junior_name, batch, plan_scope, ref_plan_id } = row
  clearFilters()
  if (school_id) {
    candSchoolFilter.value = school_id
    if (school_name && !highSchools.value.some((s) => s.id === school_id)) {
      highSchools.value = [{ id: school_id, name: school_name }, ...highSchools.value]
    }
  }
  if (junior_id) {
    candJuniorFilter.value = junior_id
    if (junior_name && !juniorSchools.value.some((s) => s.id === junior_id)) {
      juniorSchools.value = [{ id: junior_id, name: junior_name }, ...juniorSchools.value]
    }
  }
  candBatchFilter.value = batch || null
  if (ref_plan_id != null) {
    selectedPlanMeta.value = row
    const opt = planOptionItem(row)
    candPlanFilter.value = opt.key
    if (!planOptionList.value.some((o) => o.key === opt.key)) {
      planOptionList.value = [opt, ...planOptionList.value]
    }
  }
  activeView.value = 'candidates'
  ensureCandidateTabOptions()
  loadCandidates()
}

function openTrace(row) {
  router.replace({ path: '/results', query: { run: String(selectedRunId.value), candidate: String(row.id) } })
}

function closeTrace() {
  if (route.path === '/results' && route.query.candidate !== undefined) {
    router.replace({ path: '/results', query: { run: selectedRunId.value } })
  }
}

function validId(value) {
  return typeof value === 'string' && /^[1-9]\d*$/.test(value) && Number.isSafeInteger(Number(value))
}

async function hydrateTracePlanMetrics(trace, request) {
  const missing = []
  const seen = new Set()
  for (const step of trace.logs || []) {
    if (step.reason_code !== 'QUOTA_FULL' || !step.school_id || !step.batch) continue
    const jid = step.batch === 2 ? (step.junior_id ?? trace.candidate?.junior_id) : null
    const key = planMetricKey(step.batch, step.school_id, jid)
    if (key in planLastAdmittedMap.value || seen.has(key)) continue
    seen.add(key)
    missing.push({ key, batch: step.batch, school_id: step.school_id, junior_id: jid })
  }
  if (!missing.length) return
  const results = await Promise.all(
    missing.map(async (item) => {
      try {
        const res = await api.getPlanItems(selectedRunId.value, {
          batch: item.batch,
          school_id: item.school_id,
          junior_id: item.batch === 2 ? item.junior_id : undefined,
          page: 1,
          page_size: 1
        })
        return [item.key, res.items?.[0]?.last_admitted || null]
      } catch {
        return [item.key, null]
      }
    })
  )
  if (request !== traceRequest) return
  const next = { ...planLastAdmittedMap.value }
  for (const [k, v] of results) next[k] = v
  planLastAdmittedMap.value = next
}

async function loadTrace() {
  const request = ++traceRequest
  const candidate = route.query.candidate
  drawerVisible.value = candidate !== undefined
  traceData.value = null
  traceError.value = ''
  loadingTrace.value = false
  if (!drawerVisible.value) return
  if (!validId(candidate)) {
    traceError.value = '考生编号无效，请重新查找。'
    return
  }
  loadingTrace.value = true
  try {
    const trace = await api.getCandidateTrace(selectedRunId.value, Number(candidate))
    if (request !== traceRequest) return
    if (trace.candidate?.id !== Number(candidate)) {
      traceError.value = '本次模拟没有这名考生，请重新查找。'
      return
    }
    traceData.value = trace
    await hydrateTracePlanMetrics(trace, request)
  } catch {
    if (request === traceRequest) traceError.value = '无法读取该考生的投档记录，请重新查找。'
  } finally {
    if (request === traceRequest) loadingTrace.value = false
  }
}

function selectRecord(run) {
  router.replace({ path: '/results', query: { run } })
}

function disposeCharts() {
  chartResizeObserver?.disconnect()
  chartResizeObserver = null
  scoreChart?.dispose()
  batchChart?.dispose()
  scoreChart = null
  batchChart = null
  lastScoreNarrow = null
  lastBatchNarrow = null
}

async function initPage() {
  const request = ++pageRequest
  traceRequest++
  listRequest++
  schoolRequest++
  planRequest++
  juniorRequest++
  inversionRequest++
  drawerVisible.value = false
  selectedRunId.value = null
  ready.value = false
  loading.value = true
  disposeCharts()
  clearFilters()
  clearSearch()
  searchTerm.value = ''
  schoolKeyword.value = ''
  schoolPage.value = 1
  schoolStats.value = []
  schoolTotal.value = 0
  planBatchFilter.value = null
  planKeyword.value = ''
  planPage.value = 1
  planRows.value = []
  planTotal.value = 0
  juniorKeyword.value = ''
  juniorPage.value = 1
  juniorStats.value = []
  juniorTotal.value = 0
  inversionKeyword.value = ''
  inversionPage.value = 1
  inversions.value = []
  inversionTotal.value = 0
  highSchools.value = []
  juniorSchools.value = []
  planOptionList.value = []
  planLastAdmittedMap.value = {}
  loadedTabs.value = new Set()
  scoreDistributionRows.value = []
  batchSummaryRows.value = []
  loadError.value = ''
  try {
    await appStore.refreshRuns()
    if (request !== pageRequest) return
    const { run, candidate } = route.query
    if ((run !== undefined || candidate !== undefined) && !validId(run)) {
      loadError.value = '链接缺少有效的模拟编号，请重新选择记录。'
      return
    }
    const id = run ? Number(run) : appStore.activeRunId
    if (!id) return
    const record = await appStore.findRun(id)
    if (request !== pageRequest) return
    if (!record) {
      loadError.value = '这次模拟已失效或不在当前数据源中，请重新选择记录。'
      return
    }
    selectedRunId.value = id
    if (!runSucceeded(record)) {
      loadError.value = record.status === 'FAILED' ? '本次模拟校验失败，请检查规则后重新模拟。' : '本次模拟尚未完成，请稍后刷新。'
      return
    }
    appStore.setActiveRun(id)
    const tabTask =
      activeView.value === 'plans'
        ? loadPlans()
        : activeView.value === 'juniors'
          ? loadJuniors()
          : activeView.value === 'inversions'
            ? loadInversions()
            : activeView.value === 'candidates'
              ? Promise.resolve()
              : loadSchools()

    const [stats] = await Promise.all([
      api.getStats(id, { includeDetails: false }),
      tabTask,
      loadCandidates()
    ])
    if (request !== pageRequest) return
    runRuleParams.value = stats.rule_params || record.rule_params
    overview.value = stats.overview
    scoreDistributionRows.value = stats.score_distribution || []
    batchSummaryRows.value = stats.batch_summary || []
    examples.value = candidateRows.value.slice().sort((a, b) => Number(a.admitted) - Number(b.admitted)).slice(0, 3)
    if (activeView.value === 'candidates') ensureCandidateTabOptions()
    ready.value = true
    loading.value = false
    await nextTick()
    if (request !== pageRequest) return
    renderCharts(scoreDistributionRows.value, batchSummaryRows.value, runRuleParams.value)
    await loadTrace()
  } catch (err) {
    if (request !== pageRequest) return
    loadError.value = err.message || '读取模拟结果失败，请重试。'
    ready.value = false
  } finally {
    if (request === pageRequest) loading.value = false
  }
}

async function handleExport(format) {
  if (!selectedRunId.value) return
  try {
    const blob = await api.exportResults(selectedRunId.value, format)
    const isCsv = (blob.type || '').includes('csv')
    const actualExt = isCsv ? 'csv' : format
    if (format === 'xlsx' && isCsv) {
      ElMessage.warning('本地演示仅支持 CSV，已保存为 .csv 文件')
    }
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `admission_run_${selectedRunId.value}.${actualExt}`
    a.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    if (!err?.response) ElMessage.error('导出失败，请重试。')
  }
}

watch(
  [() => route.query.run, () => route.query.candidate],
  ([run]) => {
    if (route.path !== '/results') return
    if (ready.value && run === String(selectedRunId.value)) loadTrace()
    else initPage()
  }
)

watch(() => appStore.mockMode, () => {
  if (route.query.run !== undefined || route.query.candidate !== undefined) {
    router.replace({ path: '/results' })
  } else {
    initPage()
  }
})

onMounted(() => {
  window.addEventListener('resize', handleResize)
  initPage()
})

onBeforeUnmount(() => {
  pageRequest++
  searchRequest++
  schoolRequest++
  planRequest++
  juniorRequest++
  inversionRequest++
  listRequest++
  traceRequest++
  window.removeEventListener('resize', handleResize)
  disposeCharts()
})
</script>

<style scoped>
.page-header {
  align-items: center;
}

.record-select {
  width: 195px;
}

.lookup {
  display: grid;
  grid-template-columns: minmax(250px, 1fr) minmax(360px, 1.15fr);
  align-items: center;
  gap: var(--space-5);
  padding: var(--space-5);
  background: linear-gradient(110deg, var(--color-accent-soft), white 68%);
}

.partial-run {
  grid-column: 1 / -1;
  font-size: 0.875rem;
}

.search-note,
.outcome-note,
.timeline p {
  margin: 8px 0 0;
  font-size: 0.875rem;
  line-height: 1.65;
  color: var(--color-text-secondary);
}

.lookup a {
  color: var(--color-accent);
  text-underline-offset: 3px;
}

.lookup form,
.suggestions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.suggestions {
  flex-wrap: wrap;
  color: var(--color-text-secondary);
  font-size: 0.8125rem;
}

.suggestions button {
  padding: 4px 8px;
  font: inherit;
  background: white;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  color: var(--color-accent);
  cursor: pointer;
}

.suggestions button:hover {
  border-color: var(--color-accent);
}

.outcome {
  font-size: 1.0625rem;
  margin: 16px 0 0;
  color: var(--color-status-warning);
}

.outcome.is-admitted {
  color: var(--color-status-success);
}

.outcome-note {
  margin-bottom: var(--space-3);
}

.timeline {
  padding: 0 0 0 6px;
  font-size: 0.875rem;
  list-style: none;
}

.timeline li {
  padding: 0 0 16px 18px;
  border-left: 2px solid var(--color-border);
  position: relative;
}

.timeline li:last-child {
  padding-bottom: 0;
  border-color: transparent;
}

.timeline li::before {
  position: absolute;
  content: "";
  width: 10px;
  height: 10px;
  top: 5px;
  left: -6px;
  background: var(--color-accent);
  border-radius: 50%;
}

.timeline .admitted::before {
  background: var(--color-status-success);
}

.timeline p {
  margin: 4px 0;
}

.timeline .trace-meta {
  font-size: 0.8125rem;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-bg-surface);
  gap: var(--space-4);
}

.kpi-card {
  padding: var(--space-4) var(--space-5);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.kpi-label {
  font-size: 0.8125rem;
  color: var(--color-text-secondary);
}

.kpi-value {
  font-size: 1.75rem;
  font-weight: 700;
  line-height: 1.15;
  color: var(--color-text-primary);
}

.kpi-value.is-success {
  color: var(--color-status-success);
}

.kpi-value.is-accent {
  color: var(--color-accent);
}

.kpi-value.is-warn {
  color: var(--color-status-warning);
}

.charts-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-5);
}

.chart-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 14px;
}

.rule-meta {
  font-size: 0.75rem;
  color: var(--color-text-muted);
}

.chart-canvas {
  width: 100%;
  height: 420px;
}

.batch-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-3);
  margin-top: var(--space-4);
  padding-top: var(--space-4);
  border-top: 1px solid var(--color-border);
}

.batch-strip-item {
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--color-bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.batch-strip-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 0.875rem;
  color: var(--color-text-primary);
}

.batch-strip-line,
.batch-strip-last {
  font-size: 0.75rem;
  line-height: 1.5;
  color: var(--color-text-secondary);
}

.filter-inline {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-4);
  flex-wrap: wrap;
}

.muted-text {
  color: var(--color-text-muted);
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

.trace-header {
  padding: var(--space-4);
  background: var(--color-accent-soft);
  border-radius: var(--radius-lg);
  margin-bottom: var(--space-4);
}

.trace-name {
  font-size: 1.0625rem;
  font-weight: 600;
}

.trace-meta {
  font-size: 0.875rem;
  color: var(--color-text-secondary);
  margin-top: 4px;
}

.drawer-sub {
  margin: var(--space-5) 0 var(--space-3);
  font-size: 0.9375rem;
  font-weight: 600;
}

@media (max-width: 960px) {
  .batch-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 800px) {
  .lookup {
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
  }
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0;
  }
  .kpi-card {
    padding: 14px;
  }
  .kpi-value {
    font-size: 1.5rem;
  }
  .chart-canvas {
    height: 360px;
  }
  .pagination-row :deep(.el-pagination) {
    flex-wrap: wrap;
    row-gap: 8px;
  }
}

@media (max-width: 540px) {
  .surface-card {
    padding: 14px;
  }
  .toolbar-actions,
  .record-select {
    width: 100%;
  }
  .toolbar-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .toolbar-actions .record-select {
    grid-column: 1 / -1;
  }
  .toolbar-actions > .el-dropdown {
    grid-column: 2;
  }
  .pagination-row :deep(.el-pagination__sizes) {
    width: 100%;
  }
  .chart-canvas {
    height: 320px;
  }
  .batch-strip {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
