<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }}</h3>
          <span class="budget-value">{{ formatCurrency(budget, currentCurrency) }}</span>
        </div>
        <input
          v-model.number="budget"
          type="range"
          class="budget-slider"
          min="0"
          :max="maxBudget"
          :step="BUDGET_STEP"
          :disabled="maxBudget === 0"
          :aria-label="t('restocking.budget')"
        />
        <div class="slider-scale">
          <span>{{ formatCurrency(0, currentCurrency) }}</span>
          <span>{{ formatCurrency(maxBudget, currentCurrency) }}</span>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.budgetAllocated') }}</div>
          <div class="stat-value">{{ formatCurrencyWithDecimals(allocated, currentCurrency, 2) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.budgetRemaining') }}</div>
          <div class="stat-value">{{ formatCurrencyWithDecimals(remaining, currentCurrency, 2) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.recommendedItems') }}</div>
          <div class="stat-value">{{ selectedLines.length }} / {{ recommendations.length }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('orders.leadTime') }}</div>
          <div class="stat-value">{{ t('orders.leadTimeDays', { count: selectedLeadTime }) }}</div>
        </div>
      </div>

      <div v-if="lastOrder" class="confirmation">
        <div class="confirmation-title">{{ t('restocking.orderPlaced') }}: {{ lastOrder.order_number }}</div>
        <div class="confirmation-meta">
          {{ t('orders.table.totalValue') }}: {{ formatCurrencyWithDecimals(lastOrder.total_value, currentCurrency, 2) }}
          | {{ t('orders.leadTime') }}: {{ t('orders.leadTimeDays', { count: lastOrder.lead_time_days }) }}
        </div>
        <router-link to="/orders" class="confirmation-link">{{ t('restocking.viewOrders') }}</router-link>
      </div>
      <div v-if="submitError" class="error">{{ t('restocking.orderFailed') }}: {{ submitError }}</div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendedItems') }} ({{ recommendations.length }})</h3>
          <button
            type="button"
            class="restock-button primary"
            :disabled="selectedLines.length === 0 || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="recommendations.length === 0" class="loading">
          {{ demandFullyCovered ? t('restocking.allOrdered') : t('restocking.noRecommendations') }}
        </div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.select') }}</th>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th>{{ t('restocking.table.quantity') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.lineTotal') }}</th>
                <th>{{ t('restocking.table.leadTime') }}</th>
                <th>{{ t('restocking.table.supplier') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="rec in recommendations" :key="rec.sku">
                <td>
                  <input
                    v-model="selected"
                    type="checkbox"
                    :value="rec.sku"
                    :aria-label="`${t('restocking.table.select')} ${rec.sku}`"
                  />
                </td>
                <td><strong>{{ rec.sku }}</strong></td>
                <td>{{ rec.itemName }}</td>
                <td>
                  <span :class="['badge', rec.trend]">{{ t(`trends.${rec.trend}`) }}</span>
                </td>
                <td>{{ rec.quantity }}</td>
                <td>{{ formatCurrencyWithDecimals(rec.unitCost, currentCurrency, 2) }}</td>
                <td><strong>{{ formatCurrencyWithDecimals(rec.lineTotal, currentCurrency, 2) }}</strong></td>
                <td>{{ rec.leadTimeDays }}</td>
                <td>{{ rec.supplier }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="stock-note">{{ t('restocking.stockNote') }}</p>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const BUDGET_STEP = 500
const MAX_ROUNDING = 1000
const TREND_RANK = { increasing: 0, stable: 1 }

// Items that can be recommended at all: demand not decreasing and a usable unit cost
const isEligible = (f) =>
  f.trend !== 'decreasing' && Number.isFinite(f.unit_cost) && f.unit_cost > 0

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency } = useI18n()
    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])
    const submittedOrders = ref([])

    // Budget is kept in USD; it is converted only for display
    const budget = ref(0)
    const selected = ref([])

    const submitting = ref(false)
    const submitError = ref(null)
    const lastOrder = ref(null)

    // Slider max: cost of all eligible items at full forecasted quantity, rounded up to the next 1000.
    // Deliberately ignores submitted orders: a max that shrinks after an order would clamp the
    // budget, trigger the budget watcher and wipe the confirmation banner.
    const maxBudget = computed(() => {
      const total = forecasts.value
        .filter(isEligible)
        .reduce((sum, f) => sum + f.forecasted_demand * f.unit_cost, 0)
      return total > 0 ? Math.ceil(total / MAX_ROUNDING) * MAX_ROUNDING : 0
    })

    // Quantity already ordered per SKU across all submitted restocking orders
    const orderedBySku = computed(() => {
      const totals = {}
      for (const order of submittedOrders.value) {
        if (!order || !Array.isArray(order.items)) continue
        for (const item of order.items) {
          if (!item || !item.sku || !Number.isFinite(item.quantity)) continue
          totals[item.sku] = (totals[item.sku] || 0) + item.quantity
        }
      }
      return totals
    })

    // Forecasted demand (whole units) still to be ordered once submitted orders are netted out
    const remainingDemand = (f) =>
      Math.floor(f.forecasted_demand) - (orderedBySku.value[f.item_sku] || 0)

    // Recommendation rule: the target quantity of an item is its forecasted demand minus the
    // quantities already ordered in submitted restocking orders; items with nothing left are
    // excluded. Rank eligible items by trend (increasing before stable), then by
    // growth % ((forecasted - current) / current) descending. Walk the ranked list and add each
    // item at its full forecasted quantity if the line fits the remaining budget. If it does not
    // fit, reduce it to floor(remaining / unit cost) units; skip it when that is 0 and carry on,
    // since cheaper items further down the list may still fit. Amounts are computed in cents
    // to avoid floating point drift against the budget.
    const recommendations = computed(() => {
      const growth = (f) => {
        if (f.current_demand > 0) return (f.forecasted_demand - f.current_demand) / f.current_demand
        return f.forecasted_demand > 0 ? Number.MAX_SAFE_INTEGER : 0
      }

      const ranked = forecasts.value
        .filter(isEligible)
        .filter(f => remainingDemand(f) > 0)
        .sort((a, b) => {
          const rankDiff = (TREND_RANK[a.trend] ?? 2) - (TREND_RANK[b.trend] ?? 2)
          if (rankDiff !== 0) return rankDiff
          const growthA = growth(a)
          const growthB = growth(b)
          return growthA === growthB ? 0 : growthB > growthA ? 1 : -1
        })

      const result = []
      let remainingCents = Math.round(budget.value * 100)
      for (const f of ranked) {
        const unitCents = Math.round(f.unit_cost * 100)
        let quantity = remainingDemand(f)
        if (quantity * unitCents > remainingCents) {
          quantity = Math.floor(remainingCents / unitCents)
        }
        if (quantity <= 0) continue

        remainingCents -= quantity * unitCents
        result.push({
          sku: f.item_sku,
          itemName: f.item_name,
          trend: f.trend,
          quantity,
          unitCost: f.unit_cost,
          lineTotal: (quantity * unitCents) / 100,
          leadTimeDays: f.lead_time_days,
          supplier: f.supplier_name
        })
      }
      return result
    })

    // True when nothing is left to recommend because submitted orders already cover every
    // eligible item's forecasted demand (not because of a small budget or missing data)
    const demandFullyCovered = computed(() => {
      const withDemand = forecasts.value.filter(f => isEligible(f) && Math.floor(f.forecasted_demand) > 0)
      return withDemand.length > 0 && withDemand.every(f => remainingDemand(f) <= 0)
    })

    const selectedLines = computed(() =>
      recommendations.value.filter(rec => selected.value.includes(rec.sku))
    )

    const allocated = computed(() =>
      selectedLines.value.reduce((sum, rec) => sum + rec.lineTotal, 0)
    )

    const remaining = computed(() => Math.max(0, budget.value - allocated.value))

    const selectedLeadTime = computed(() =>
      selectedLines.value.reduce((max, rec) => Math.max(max, rec.leadTimeDays || 0), 0)
    )

    const selectAllRecommended = () => {
      selected.value = recommendations.value.map(rec => rec.sku)
    }

    // Any budget change re-ticks every recommended item and clears the previous result banners
    watch(budget, () => {
      selectAllRecommended()
      lastOrder.value = null
      submitError.value = null
    })

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        // Both are required: a failed orders fetch must not be ignored, or demand could be ordered twice
        const [forecastData, orderData] = await Promise.all([
          api.getDemandForecasts(),
          api.getRestockingOrders()
        ])
        forecasts.value = forecastData
        submittedOrders.value = orderData
        // Default budget: half of the slider range, rounded to the step
        budget.value = Math.round(maxBudget.value / 2 / BUDGET_STEP) * BUDGET_STEP
        selectAllRecommended()
      } catch (err) {
        error.value = 'Failed to load demand forecasts and restocking orders: ' + err.message
      } finally {
        loading.value = false
      }
    }

    const placeOrder = async () => {
      if (selectedLines.value.length === 0 || submitting.value) return
      try {
        submitting.value = true
        submitError.value = null
        lastOrder.value = null
        const order = await api.createRestockingOrder({
          budget: budget.value,
          items: selectedLines.value.map(rec => ({ sku: rec.sku, quantity: rec.quantity }))
        })
        lastOrder.value = order
        // Net the new order out of the demand right away so the proposal recomputes
        submittedOrders.value = [...submittedOrders.value, order]
        // Untick everything so a second click cannot submit the same lines again;
        // the button re-enables once the user ticks an item or moves the budget
        selected.value = []
      } catch (err) {
        const detail = err.response?.data?.detail
        submitError.value = typeof detail === 'string' ? detail : err.message
        console.error('Failed to place restocking order:', err)
      } finally {
        submitting.value = false
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      currentCurrency,
      formatCurrency,
      formatCurrencyWithDecimals,
      BUDGET_STEP,
      loading,
      error,
      budget,
      maxBudget,
      selected,
      recommendations,
      demandFullyCovered,
      selectedLines,
      allocated,
      remaining,
      selectedLeadTime,
      submitting,
      submitError,
      lastOrder,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-value {
  font-size: 1.5rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.budget-slider {
  width: 100%;
  accent-color: #2563eb;
  cursor: pointer;
}

.budget-slider:disabled {
  cursor: not-allowed;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  margin-top: 0.25rem;
  font-size: 0.813rem;
  color: #64748b;
}

.restock-button {
  padding: 0.5rem 1rem;
  border: none;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
  white-space: nowrap;
}

.restock-button.primary {
  background: #2563eb;
  color: white;
}

.restock-button.primary:hover:not(:disabled) {
  background: #1d4ed8;
  transform: translateY(-1px);
  box-shadow: 0 2px 4px rgba(37, 99, 235, 0.3);
}

.restock-button:disabled {
  background: #cbd5e1;
  color: #64748b;
  cursor: not-allowed;
}

.confirmation {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-left: 4px solid #059669;
  border-radius: 8px;
  padding: 1rem 1.25rem;
  margin-bottom: 1.25rem;
}

.confirmation-title {
  font-weight: 700;
  color: #065f46;
  margin-bottom: 0.25rem;
}

.confirmation-meta {
  font-size: 0.875rem;
  color: #334155;
  margin-bottom: 0.5rem;
}

.confirmation-link {
  font-size: 0.875rem;
  font-weight: 600;
  color: #2563eb;
  text-decoration: none;
}

.confirmation-link:hover {
  text-decoration: underline;
}

.stock-note {
  margin-top: 0.75rem;
  font-size: 0.813rem;
  color: #64748b;
}

input[type="checkbox"] {
  accent-color: #2563eb;
  cursor: pointer;
}
</style>
