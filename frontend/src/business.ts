// Ai修改+2026-12-30 09:23：手动投保、理赔的数据类型和接口
import { API_BASE, authorizedBusinessRequest as request } from './api';
import type { InsuranceCategory } from './types';

export interface Applicant {
  holder_name: string;
  insured_name: string;
  phone: string;
}

export interface Order {
  id: string;
  order_number: string;
  product_name: string;
  created_at: string;
  total_premium: number;
  status: string;
}

export interface Policy {
  id: string;
  policy_number: string;
  product_name: string;
  application_no: string | null;
  holder_name: string | null;
  insured_name: string | null;
  insurer: string;
  premium_amount: number | null;
  category: InsuranceCategory;
  effective_at: string;
  expires_at: string | null;
  status: string;
}

interface Material { id: string; name: string }

export interface Claim {
  id: string;
  claim_number: string | null;
  policy_number: string | null;
  insured_name: string | null;
  product_name: string;
  amount: number | null;
  status: string;
  incident_date: string | null;
  description: string | null;
  submitted_at: string;
  review_note: string | null;
  reviewed_at: string | null;
  reviewer: string | null;
  materials: Material[];
}

export interface Opinion {
  reviewer: string;
  note: string;
  action: 'approved' | 'rejected';
}

export const money = (value: number | null) => value == null ? '—' :
  Number(value).toLocaleString('zh-CN', { style: 'currency', currency: 'CNY' });

export const dateText = (value: string | null) => value ?
  new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'medium' }).format(new Date(value)) : '—';

export function business(user: number) {
  function post(path: string, body?: FormData | object, key?: string) {
    return request<{ id: string }>(path, user, {
      method: 'POST',
      body: body instanceof FormData ? body : JSON.stringify(body),
      headers: key ? { 'x-review-key': key } : {},
    });
  }
  return {
    orders: () => request<Order[]>('/orders', user),
    apply: (body: Applicant & { product_id: number; plan_id: string | null; item_id: string | null; request_id: string }) =>
      post('/orders', body),
    pay: (id: string) => post('/orders/' + id + '/pay'),
    policies: () => request<Policy[]>('/policies', user),
    claims: () => request<Claim[]>('/claims', user),
    submit: (data: FormData) => post('/claims', data),
    queue: (key: string) => request<Claim[]>('/review/claims', user, { headers: { 'x-review-key': key } }),
    review: (id: string, body: Opinion, key: string) => post('/review/claims/' + id, body, key),
    async download(material: Material, key: string) {
      const res = await fetch(API_BASE + '/materials/' + material.id, {
        headers: { 'x-user-id': String(user), ...(key ? { 'x-review-key': key } : {}) },
      });
      if (!res.ok) throw new Error('材料下载失败，请检查权限');
      const url = URL.createObjectURL(await res.blob());
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = material.name;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    },
  };
}
