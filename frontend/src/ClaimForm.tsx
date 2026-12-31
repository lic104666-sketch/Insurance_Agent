// Ai修改+2026-12-30 19:07+手动理赔与聊天理赔共用申请表
import { Button } from 'antd';
import type { ReactNode } from 'react';
import type { Policy } from './business';

const day = (value: string) => new Date(new Date(value).getTime() + 8 * 3600000).toISOString().slice(0, 10);

interface ClaimFormProps {
  policy: Pick<Policy, 'id' | 'effective_at' | 'expires_at'>;
  busy: boolean;
  feedback?: ReactNode;
  onSubmit: (form: FormData) => void;
  onCancel?: () => void;
}

export function ClaimForm({ policy, busy, feedback, onSubmit, onCancel }: ClaimFormProps) {
  const today = day(new Date().toISOString());
  const expiry = policy.expires_at ? day(policy.expires_at) : today;

  return (
    <form className="biz-form" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      form.set('policy_id', policy.id);
      onSubmit(form);
    }}>
      <div className="biz-names">
        <label>出险日期
          <input name="incident_date" type="date" required min={day(policy.effective_at)}
            max={expiry < today ? expiry : today} />
        </label>
        <label>申请金额（元）
          <input name="amount" type="number" required min="0.01" step="0.01" max="999999999999.99" placeholder="0.00" />
        </label>
      </div>
      <label>事故经过
        <textarea name="description" rows={3} maxLength={1500} required placeholder="简述出险地点、发生经过及就诊情况" />
      </label>
      <label>证明材料
        <input type="file" name="files" required multiple accept=".pdf,.png,.jpg,.jpeg" />
      </label>
      <small>仅上传测试文件，例如模拟发票、诊断证明。支持 PDF、JPG、PNG，共 1 至 3 份，每份不超过 5 MB。</small>
      {feedback}
      <Button htmlType="submit" type="primary" loading={busy}>提交理赔申请</Button>
      {onCancel && <Button disabled={busy} onClick={onCancel}>取消申请</Button>}
    </form>
  );
}
