<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="isOpen && backlogItem" class="modal-overlay" @click="close">
        <div
          class="modal-container"
          role="dialog"
          aria-modal="true"
          aria-labelledby="po-modal-title"
          @click.stop
        >
          <div class="modal-header">
            <h3 id="po-modal-title" class="modal-title">
              {{ mode === 'view' ? t('purchaseOrder.viewTitle') : t('purchaseOrder.createTitle') }}
            </h3>
            <button
              type="button"
              class="close-button"
              :aria-label="t('common.close')"
              @click="close"
            >
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path d="M15 5L5 15M5 5L15 15" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
              </svg>
            </button>
          </div>

          <!-- Backlog item summary (read-only, shown in both modes) -->
          <div class="modal-body">
            <div class="info-grid item-summary">
              <div class="info-item">
                <div class="info-label">{{ t('purchaseOrder.sku') }}</div>
                <div class="info-value mono">{{ backlogItem.item_sku }}</div>
              </div>
              <div class="info-item">
                <div class="info-label">{{ t('purchaseOrder.itemName') }}</div>
                <div class="info-value">{{ translateProductName(backlogItem.item_name) }}</div>
              </div>
              <div class="info-item">
                <div class="info-label">{{ t('purchaseOrder.orderId') }}</div>
                <div class="info-value mono">{{ backlogItem.order_id }}</div>
              </div>
              <div class="info-item">
                <div class="info-label">{{ t('purchaseOrder.shortage') }}</div>
                <div class="info-value danger">{{ shortage }} {{ t('purchaseOrder.units') }}</div>
              </div>
            </div>

            <!-- Create mode -->
            <form
              v-if="mode !== 'view'"
              class="po-form"
              novalidate
              @submit.prevent="submit"
            >
              <div class="form-group">
                <label for="po-supplier">{{ t('purchaseOrder.supplierName') }} *</label>
                <input
                  id="po-supplier"
                  ref="firstInput"
                  v-model="form.supplier_name"
                  type="text"
                  class="form-input"
                  :class="{ invalid: errors.supplier_name }"
                  :placeholder="t('purchaseOrder.supplierNamePlaceholder')"
                  :aria-invalid="!!errors.supplier_name"
                  aria-describedby="po-supplier-error"
                  :disabled="saving"
                />
                <p v-if="errors.supplier_name" id="po-supplier-error" class="field-error" role="alert">
                  {{ errors.supplier_name }}
                </p>
              </div>

              <div class="form-row">
                <div class="form-group">
                  <label for="po-quantity">{{ t('purchaseOrder.quantity') }} *</label>
                  <input
                    id="po-quantity"
                    v-model.number="form.quantity"
                    type="number"
                    min="1"
                    step="1"
                    class="form-input"
                    :class="{ invalid: errors.quantity }"
                    :aria-invalid="!!errors.quantity"
                    aria-describedby="po-quantity-error"
                    :disabled="saving"
                  />
                  <p v-if="errors.quantity" id="po-quantity-error" class="field-error" role="alert">
                    {{ errors.quantity }}
                  </p>
                </div>

                <div class="form-group">
                  <label for="po-unit-cost">{{ t('purchaseOrder.unitCost') }} *</label>
                  <input
                    id="po-unit-cost"
                    v-model.number="form.unit_cost"
                    type="number"
                    min="0"
                    step="0.01"
                    class="form-input"
                    :class="{ invalid: errors.unit_cost }"
                    :aria-invalid="!!errors.unit_cost"
                    aria-describedby="po-unit-cost-error"
                    :disabled="saving"
                  />
                  <p v-if="errors.unit_cost" id="po-unit-cost-error" class="field-error" role="alert">
                    {{ errors.unit_cost }}
                  </p>
                </div>
              </div>

              <div class="form-group">
                <label for="po-delivery-date">{{ t('purchaseOrder.expectedDeliveryDate') }} *</label>
                <input
                  id="po-delivery-date"
                  v-model="form.expected_delivery_date"
                  type="date"
                  class="form-input"
                  :class="{ invalid: errors.expected_delivery_date }"
                  :aria-invalid="!!errors.expected_delivery_date"
                  aria-describedby="po-delivery-date-error"
                  :disabled="saving"
                />
                <p v-if="errors.expected_delivery_date" id="po-delivery-date-error" class="field-error" role="alert">
                  {{ errors.expected_delivery_date }}
                </p>
              </div>

              <div class="form-group">
                <label for="po-notes">{{ t('purchaseOrder.notes') }}</label>
                <textarea
                  id="po-notes"
                  v-model="form.notes"
                  rows="3"
                  class="form-input"
                  :placeholder="t('purchaseOrder.notesPlaceholder')"
                  :disabled="saving"
                ></textarea>
              </div>

              <div v-if="totalCost !== null" class="total-line">
                <span>{{ t('purchaseOrder.totalCost') }}</span>
                <strong>{{ formatMoney(totalCost) }}</strong>
              </div>

              <div v-if="submitError" class="alert-error" role="alert">{{ submitError }}</div>
            </form>

            <!-- View mode -->
            <div v-else class="po-view">
              <div v-if="loadingPO" class="state-message">{{ t('common.loading') }}</div>
              <div v-else-if="loadError" class="alert-error" role="alert">{{ loadError }}</div>
              <div v-else-if="purchaseOrder" class="info-grid">
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.poId') }}</div>
                  <div class="info-value mono">{{ purchaseOrder.id }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.status') }}</div>
                  <div class="info-value">
                    <span class="badge">{{ statusLabel(purchaseOrder.status) }}</span>
                  </div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.supplierName') }}</div>
                  <div class="info-value">{{ purchaseOrder.supplier_name }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.quantity') }}</div>
                  <div class="info-value">{{ purchaseOrder.quantity }} {{ t('purchaseOrder.units') }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.unitCost') }}</div>
                  <div class="info-value">{{ formatMoney(purchaseOrder.unit_cost) }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.totalCost') }}</div>
                  <div class="info-value">{{ formatMoney(purchaseOrder.quantity * purchaseOrder.unit_cost) }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.expectedDeliveryDate') }}</div>
                  <div class="info-value">{{ formatDate(purchaseOrder.expected_delivery_date) }}</div>
                </div>
                <div class="info-item">
                  <div class="info-label">{{ t('purchaseOrder.createdDate') }}</div>
                  <div class="info-value">{{ formatDate(purchaseOrder.created_date) }}</div>
                </div>
                <div class="info-item full-row">
                  <div class="info-label">{{ t('purchaseOrder.notes') }}</div>
                  <div class="info-value notes-value">{{ purchaseOrder.notes || '-' }}</div>
                </div>
              </div>
            </div>
          </div>

          <div class="modal-footer">
            <template v-if="mode !== 'view'">
              <button type="button" class="btn-secondary" :disabled="saving" @click="close">
                {{ t('common.cancel') }}
              </button>
              <button type="button" class="btn-primary" :disabled="saving" @click="submit">
                {{ saving ? t('purchaseOrder.saving') : t('purchaseOrder.submit') }}
              </button>
            </template>
            <button v-else type="button" class="btn-secondary" @click="close">
              {{ t('common.close') }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick, onBeforeUnmount } from 'vue'
import { useI18n } from '../composables/useI18n'
import { api } from '../api'
import { formatCurrencyWithDecimals } from '../utils/currency'

const props = defineProps({
  isOpen: {
    type: Boolean,
    default: false
  },
  backlogItem: {
    type: Object,
    default: null
  },
  mode: {
    type: String,
    default: 'create',
    validator: (value) => ['create', 'view'].includes(value)
  }
})

const emit = defineEmits(['close', 'po-created'])

const { t, translateProductName, currentLocale, currentCurrency } = useI18n()

const firstInput = ref(null)

// Create-mode state
const form = reactive({
  supplier_name: '',
  quantity: 1,
  unit_cost: '',
  expected_delivery_date: '',
  notes: ''
})
const submitted = ref(false)
const saving = ref(false)
const submitError = ref(null)

// View-mode state
const purchaseOrder = ref(null)
const loadingPO = ref(false)
const loadError = ref(null)

// Incremented on every open so a late API response from a previous
// open/item cannot overwrite the state of the current one.
let sessionId = 0

const shortage = computed(() => {
  if (!props.backlogItem) return 0
  return Math.max(0, props.backlogItem.quantity_needed - props.backlogItem.quantity_available)
})

// Client-side validation; messages only surface after the first submit attempt.
const errors = computed(() => {
  if (!submitted.value) return {}
  const result = {}
  if (!form.supplier_name.trim()) {
    result.supplier_name = t('purchaseOrder.errors.supplierRequired')
  }
  if (!Number.isInteger(form.quantity) || form.quantity <= 0) {
    result.quantity = t('purchaseOrder.errors.quantityInvalid')
  }
  if (typeof form.unit_cost !== 'number' || !Number.isFinite(form.unit_cost) || form.unit_cost <= 0) {
    result.unit_cost = t('purchaseOrder.errors.unitCostInvalid')
  }
  if (!form.expected_delivery_date || isNaN(new Date(form.expected_delivery_date).getTime())) {
    result.expected_delivery_date = t('purchaseOrder.errors.deliveryDateRequired')
  }
  return result
})

const totalCost = computed(() => {
  if (Number.isInteger(form.quantity) && form.quantity > 0 &&
      typeof form.unit_cost === 'number' && form.unit_cost > 0) {
    return form.quantity * form.unit_cost
  }
  return null
})

const formatMoney = (amount) => {
  const value = Number(amount)
  if (!Number.isFinite(value)) return '-'
  return formatCurrencyWithDecimals(value, currentCurrency.value, 2)
}

const formatDate = (dateString) => {
  if (!dateString) return '-'
  const date = new Date(dateString)
  if (isNaN(date.getTime())) return '-'
  const options = { year: 'numeric', month: 'short', day: 'numeric' }
  // Date-only strings (YYYY-MM-DD) parse as UTC midnight; format in UTC so the
  // day does not shift backwards in timezones west of UTC.
  if (/^\d{4}-\d{2}-\d{2}$/.test(dateString)) options.timeZone = 'UTC'
  return date.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', options)
}

// Fall back to the raw backend value when a status has no translation.
const statusLabel = (status) => {
  if (!status) return '-'
  // Locale keys are lowercase but the backend sends capitalized statuses ("Created")
  const key = `purchaseOrder.statuses.${String(status).toLowerCase()}`
  const translated = t(key)
  return translated === key ? status : translated
}

// FastAPI returns {detail: string} or, for 422, {detail: [{msg, loc, ...}]}.
const extractErrorMessage = (err, fallback) => {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map(d => (typeof d === 'string' ? d : d?.msg))
      .filter(Boolean)
    if (messages.length > 0) return messages.join('; ')
  }
  return fallback
}

const resetState = () => {
  form.supplier_name = ''
  form.quantity = Math.max(1, shortage.value)
  form.unit_cost = ''
  form.expected_delivery_date = ''
  form.notes = ''
  submitted.value = false
  saving.value = false
  submitError.value = null
  purchaseOrder.value = null
  loadingPO.value = false
  loadError.value = null
}

const loadPurchaseOrder = async (session) => {
  const item = props.backlogItem
  if (!item) return
  // Already attached by Dashboard after creation in this session
  if (item.purchase_order) {
    purchaseOrder.value = item.purchase_order
    return
  }
  loadingPO.value = true
  try {
    const po = await api.getPurchaseOrderByBacklogItem(item.id)
    if (session !== sessionId) return
    purchaseOrder.value = po
  } catch (err) {
    if (session !== sessionId) return
    console.error('Failed to load purchase order:', err)
    loadError.value = extractErrorMessage(err, t('purchaseOrder.errors.loadFailed'))
  } finally {
    if (session === sessionId) loadingPO.value = false
  }
}

const submit = async () => {
  if (saving.value || !props.backlogItem) return
  submitted.value = true
  submitError.value = null
  if (Object.keys(errors.value).length > 0) return

  const session = sessionId
  saving.value = true
  try {
    const created = await api.createPurchaseOrder({
      backlog_item_id: props.backlogItem.id,
      supplier_name: form.supplier_name.trim(),
      quantity: form.quantity,
      unit_cost: form.unit_cost,
      expected_delivery_date: form.expected_delivery_date,
      notes: form.notes.trim()
    })
    // Always notify the parent, even if the modal was closed meanwhile,
    // so the backlog row reflects the PO that now exists server-side.
    emit('po-created', created)
  } catch (err) {
    if (session !== sessionId) return
    console.error('Failed to create purchase order:', err)
    submitError.value = extractErrorMessage(err, t('purchaseOrder.errors.saveFailed'))
  } finally {
    if (session === sessionId) saving.value = false
  }
}

const close = () => {
  emit('close')
}

const onKeydown = (event) => {
  if (event.key === 'Escape') close()
}

// Escape listener only lives while the modal is open.
watch(
  () => props.isOpen,
  async (open) => {
    if (open) {
      sessionId += 1
      resetState()
      document.addEventListener('keydown', onKeydown)
      if (props.mode === 'view') {
        loadPurchaseOrder(sessionId)
      } else {
        await nextTick()
        firstInput.value?.focus()
      }
    } else {
      sessionId += 1
      document.removeEventListener('keydown', onKeydown)
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
  padding: 1rem;
}

.modal-container {
  background: white;
  border-radius: 12px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.15);
  max-width: 640px;
  width: 100%;
  max-height: 90vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.5rem;
  border-bottom: 1px solid #e2e8f0;
}

.modal-title {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.close-button {
  background: none;
  border: none;
  color: #64748b;
  cursor: pointer;
  padding: 0.5rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  transition: all 0.15s ease;
}

.close-button:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 1.5rem 2rem 2rem;
}

.info-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 1.25rem 1.5rem;
}

.item-summary {
  padding: 1rem 1.25rem;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  margin-bottom: 1.5rem;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  min-width: 0;
}

.info-item.full-row {
  grid-column: 1 / -1;
}

.info-label {
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
}

.info-value {
  font-size: 0.938rem;
  color: #0f172a;
  font-weight: 500;
  overflow-wrap: anywhere;
}

.info-value.mono {
  font-family: 'Monaco', 'Courier New', monospace;
  color: #2563eb;
}

.info-value.danger {
  color: #dc2626;
  font-weight: 600;
}

.notes-value {
  white-space: pre-wrap;
  font-weight: 400;
}

.badge {
  display: inline-block;
  padding: 0.25rem 0.625rem;
  border-radius: 6px;
  background: #dbeafe;
  color: #1e40af;
  font-size: 0.813rem;
  font-weight: 600;
}

.po-form {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.form-row {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 1rem;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  min-width: 0;
}

.form-group label {
  font-size: 0.813rem;
  font-weight: 600;
  color: #334155;
}

.form-input {
  padding: 0.625rem 0.75rem;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  font-size: 0.938rem;
  font-family: inherit;
  color: #0f172a;
  background: white;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

textarea.form-input {
  resize: vertical;
}

.form-input:focus {
  outline: none;
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.15);
}

.form-input:disabled {
  background: #f1f5f9;
  color: #64748b;
}

.form-input.invalid {
  border-color: #ef4444;
}

.field-error {
  margin: 0;
  font-size: 0.813rem;
  color: #dc2626;
}

.total-line {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 1rem;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  font-size: 0.875rem;
  color: #475569;
}

.total-line strong {
  color: #0f172a;
  font-size: 1rem;
}

.alert-error {
  padding: 0.75rem 1rem;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 8px;
  color: #991b1b;
  font-size: 0.875rem;
}

.state-message {
  padding: 2rem;
  text-align: center;
  color: #64748b;
  font-size: 0.875rem;
}

.modal-footer {
  padding: 1.5rem;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
}

.btn-secondary,
.btn-primary {
  padding: 0.625rem 1.25rem;
  border-radius: 8px;
  font-weight: 500;
  font-size: 0.875rem;
  cursor: pointer;
  transition: all 0.15s ease;
  font-family: inherit;
}

.btn-secondary {
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  color: #334155;
}

.btn-secondary:hover:not(:disabled) {
  background: #e2e8f0;
  border-color: #cbd5e1;
}

.btn-primary {
  background: #0f172a;
  border: 1px solid #0f172a;
  color: white;
}

.btn-primary:hover:not(:disabled) {
  background: #1e293b;
}

.btn-secondary:disabled,
.btn-primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

@media (max-width: 520px) {
  .info-grid,
  .form-row {
    grid-template-columns: 1fr;
  }
}

/* Modal transition animations */
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-active .modal-container,
.modal-leave-active .modal-container {
  transition: transform 0.2s ease;
}

.modal-enter-from .modal-container,
.modal-leave-to .modal-container {
  transform: scale(0.95);
}
</style>
