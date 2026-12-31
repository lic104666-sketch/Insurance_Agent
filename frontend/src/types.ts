export type InsuranceCategory = 'medical' | 'critical_illness' | 'life' | 'accident';

export interface Product {
  id: number;
  name: string;
  clause_name: string;
  category: InsuranceCategory;
  insurer: string;
  image_url: string | null;
  description: string;
  min_premium: number;
  max_premium: number | null;
  target_group: string;
  highlights: string[];
  status: string;
}

export interface UserSummary {
  id: number;
  username: string;
  email: string;
  displayName: string | null;
}

export interface AuthSession {
  user: UserSummary;
}

export interface ChatThread {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  additionalInfo?: AdditionalInfo[];
  additional_info?: unknown;
}

export interface ChatHistory {
  thread_id: string;
  messages: ChatMessage[];
  interrupt: ChatInterrupt | null; // Ai修改+2026-12-30 17:09+恢复方案和投保支付确认
  additional_info?: unknown;
}

// Ai修改+2026-12-30 17:09+分开定义方案确认和模拟支付确认
interface InterruptBase {
  interrupt_id: string;
  confirm_info: string;
  action: Array<'approve' | 'reject'>;
}

export interface PlanInterrupt extends InterruptBase {
  type: 'save_plan';
  plan: unknown;
}

export interface PurchaseInterrupt extends InterruptBase {
  type: 'purchase';
  order: {
    id: string;
    order_number: string;
    product_name: string;
    holder_name: string;
    insured_name: string;
    phone_tail: string;
    total_premium: number;
  };
}

// Ai修改+2026-12-30 19:08+理赔中断携带保单信息和材料提示
export interface ClaimInterrupt extends InterruptBase {
  type: 'claim_application';
  policy: {
    id: string;
    policy_number: string;
    product_name: string;
    effective_at: string;
    expires_at: string | null;
  };
  required_materials: string[];
}

export type ChatInterrupt = PlanInterrupt | PurchaseInterrupt | ClaimInterrupt;

export interface ClauseSource {
  source_id: string;
  clause_name?: string | null;
  document_name?: string | null;
  section_path?: string | string[] | null;
  clause_no?: string | null;
  content?: string | null;
  score?: number | null;
  [key: string]: unknown;
}

export interface AdditionalProduct {
  id?: number | string;
  plan_id?: string | null;
  product_id?: number | string;
  name?: string;
  product_name?: string;
  category?: string;
  image_url?: string | null;
  description?: string | null;
  min_premium?: number | string | null;
  annual_premium_budget?: number | string | null;
  target_group?: string | null;
  highlights?: string[];
  recommendation_reason?: string | null;
  reason?: string | null;
  status?: string | null;
  [key: string]: unknown;
}

export interface AdditionalPolicy {
  id?: string;
  policy_number?: string | null;
  application_no?: string | null;
  status?: string | null;
  effective_at?: string | null;
  expires_at?: string | null;
  holder_name?: string | null;
  insured_name?: string | null;
  insured_id_no_masked?: string | null;
  insured_phone?: string | null;
  coverage_amount?: number | string | null;
  premium_amount?: number | string | null;
  payment_frequency?: string | null;
  product_id?: number | string;
  product?: AdditionalProduct;
  coverage_snapshot?: Record<string, unknown> | null;
  policy_snapshot?: Record<string, unknown> | null;
  [key: string]: unknown;
}

export type AdditionalInfo =
  | { type: 'clause_sources'; sources: ClauseSource[] }
  | { type: 'products'; title: string; products: AdditionalProduct[] }
  | { type: 'policies'; title: string; policies: AdditionalPolicy[] };
