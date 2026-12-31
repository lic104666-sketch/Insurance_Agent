// Ai修改+2026-12-30 09:27：个人业务中心与独立口令保护的演示审核台
import { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Descriptions, Empty, Form, Input, Modal, Radio, Spin, Tabs, Tag, message } from 'antd';
import { FileProtectOutlined, ReloadOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import { business, dateText, money } from './business';
import type { Claim, Opinion, Order, Policy } from './business';
import type { AuthSession } from './types';
import { CATEGORY_LABELS } from './categoryLabels';
import { ClaimForm } from './ClaimForm'; // Ai修改+2026-12-30 19:11+共用理赔申请表

const tabs = [
  { key: 'policies', label: '我的保单' },
  { key: 'orders', label: '我的订单' },
  { key: 'claims', label: '理赔记录' },
  { key: 'review', label: '人工审核' },
];

const statuses: Record<string, string> = {
  pending_payment: '待支付', completed: '已出单', cancelled: '已取消', pending: '待生效',
  active: '保障中', expired: '已到期', terminated: '已终止', submitted: '待审核',
  reviewing: '审核中', approved: '审核通过', rejected: '已驳回', paid: '已赔付',
};

function Status({ value }: { value: string }) {
  const color = ['completed','active','approved','paid'].includes(value) ? 'cyan' :
    value === 'rejected' ? 'red' : ['pending_payment','reviewing','submitted'].includes(value) ? 'orange' : 'default';
  return <Tag color={color}>{statuses[value] || value}</Tag>;
}

const reason = (e: unknown) => e instanceof Error ? e.message : '操作未成功，请重试';

export function BusinessPage({ session }: { session: AuthSession }) {
  const api = useMemo(() => business(session.user.id), [session.user.id]);
  const params = new URLSearchParams(window.location.search);
  const initialTab = tabs.find(t => t.key === params.get('tab'))?.key || 'policies';
  const [tab, setTab] = useState(initialTab);
  const [focus, setFocus] = useState(params.get('id'));
  const [revision, reload] = useState(0);
  const [orders, setOrders] = useState<Order[]>([]);
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [policy, setPolicy] = useState<Policy>();
  const [claim, setClaim] = useState<Claim>();
  const [payment, setPayment] = useState<Order>();
  const [applying, setApplying] = useState(false);
  const [reviewKey, setReviewKey] = useState('');
  const [error, setError] = useState('');
  const [modalError, setModalError] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const reviewing = tab === 'review';
  const [toast, holder] = message.useMessage();

  function close() {
    setPolicy(undefined);
    setPayment(undefined);
    setClaim(undefined);
    setApplying(false);
    setModalError('');
    setFocus(null);
    history.replaceState(null, '', '/business?tab=' + tab);
  }

  function change(key: string, id?: string) {
    close();
    if (key !== 'review') setReviewKey('');
    setClaims([]);
    setLoading(true);
    setTab(key);
    setFocus(id ?? null);
    history.replaceState(null, '', '/business?tab=' + key + (id ? '&id=' + id : ''));
    reload(v => v + 1);
  }

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError('');
    async function load() {
      if (tab === 'policies') {
        const rows = await api.policies();
        if (alive) {
          setPolicies(rows);
          if (focus) setPolicy(rows.find(p => p.id === focus || p.application_no === focus));
        }
      } else if (tab === 'orders') {
        const rows = await api.orders();
        if (alive) setOrders(rows);
      } else if (tab !== 'review' || reviewKey) {
        const rows = tab === 'review' ? await api.queue(reviewKey) : await api.claims();
        if (alive) {
          setClaims(rows);
          if (focus) setClaim(rows.find(c => c.id === focus));
        }
      }
    }
    load().catch(e => { if (alive) setError(reason(e)); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [api, tab, focus, revision, reviewKey]);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setModalError('');
    try { await action(); }
    catch (e) { setModalError(reason(e)); }
    finally { setBusy(false); }
  }

  const count = tab === 'orders' ? orders.length : tab === 'policies' ? policies.length : claims.length;
  const feedback = modalError && <Alert showIcon type="error" message={modalError} />;
  const dismiss = () => { if (!busy) close(); };

  return <div className="application-page">
    {holder}
    <header className="biz-header">
      <a className="brand" href="/"><SafetyCertificateOutlined className="brand__mark" /><strong>安心保</strong></a>
      <div><span className="user-name">{session.user.displayName || session.user.username}</span>　<Button href="/">返回首页</Button></div>
    </header>
    <main className="application-shell">
      <div className="biz-intro">
        <div><h1>保单与理赔</h1><p>教学演示 · 请使用虚构信息和测试材料</p></div>
        <Button type="primary" href="/#products">选择产品投保</Button>
      </div>
      <div className="biz-panel">
        <Tabs activeKey={tab} items={tabs} onChange={key => change(key)}
          tabBarExtraContent={<Button type="text" title="刷新记录" aria-label="刷新记录" icon={<ReloadOutlined />}
            onClick={() => reload(v => v + 1)} />} />
        {reviewing && !reviewKey ? <Form className="biz-auth" layout="vertical" onFinish={({ key }) => setReviewKey(key.trim())}>
          <h2>进入人工审核台</h2>
          {/* Ai修改+2026-12-30 09:47：审核范围包含历史案件 */}
          <p>这里显示待审核和审核中的案件。请使用后端配置的审核口令，未配置时可在启动终端查看临时口令。</p>
          <Form.Item name="key" label="审核口令" rules={[{ required: true, whitespace: true, message: '请输入审核口令' }]}>
            <Input.Password autoComplete="off" /></Form.Item>
          <Button type="primary" htmlType="submit">进入审核台</Button>
        </Form> : <>
          {reviewing && <div className="biz-row"><span>待审核案件 · 本次审核不会实际付款</span>
            <Button onClick={() => { setReviewKey(''); setClaims([]); }}>退出审核台</Button></div>}
          {loading ? <div className="biz-empty"><Spin /></div> :
            error ? <Alert showIcon type="error" message={error} action={<Button onClick={() => reload(v => v + 1)}>重试</Button>} /> :
            !count ? <Empty className="biz-empty" description={reviewing ? '暂无待审核案件' : '暂无记录'} /> :
            tab === 'policies' ? policies.map(p => <article key={p.id} className="biz-record">
              <div>
                <div className="biz-title"><FileProtectOutlined /> <h3>{p.product_name}</h3><Status value={p.status} /></div>
                <p>保单号　{p.policy_number}</p>
                <p>保障期　{dateText(p.effective_at)} 至 {p.expires_at ? dateText(p.expires_at) : '长期'}</p>
              </div>
              <div className="biz-tools">
                <Button onClick={() => setPolicy(p)}>保单详情</Button>
                {['active','expired'].includes(p.status) && <Button type="primary" onClick={() => { setPolicy(p); setApplying(true); }}>申请理赔</Button>}
              </div>
            </article>) :
            tab === 'orders' ? orders.map(o => <article key={o.id} className="biz-record">
              <div><div className="biz-title"><h3>{o.product_name}</h3><Status value={o.status} /></div>
                <p>订单号　{o.order_number}</p><p>{dateText(o.created_at)}　·　{money(o.total_premium)}</p>
              </div>
              {o.status === 'pending_payment' && <Button type="primary" onClick={() => setPayment(o)}>继续支付</Button>}
              {o.status === 'completed' && <Button onClick={() => change('policies',o.order_number)}>查看保单</Button>}
            </article>) :
            claims.map(c => <article key={c.id} className="biz-record">
              <div><div className="biz-title"><h3>{c.product_name || '理赔申请'}</h3><Status value={c.status} /></div>
                <p>案件号　{c.claim_number || c.id}</p><p>{dateText(c.submitted_at)} 提交　·　申请金额 {money(c.amount)}</p>
              </div>
              <Button type={reviewing ? 'primary' : 'default'} onClick={() => setClaim(c)}>{reviewing ? '审核案件' : '查看进度'}</Button>
            </article>)}
        </>}
      </div>
    </main>
    <Modal open={!!payment} title="确认模拟支付" confirmLoading={busy} onCancel={dismiss}
      okText="确认模拟支付" cancelText="取消" onOk={() => payment && void run(async () => {
        const result = await api.pay(payment.id);
        toast.success('模拟出单成功');
        change('policies', result.id);
      })}>
      <p>{payment?.product_name}　{money(payment?.total_premium ?? null)}</p>
      <p>仅供演示，不会实际扣款。</p>{feedback}
    </Modal>

    <Modal open={!!policy} title={applying ? '申请理赔' : '保单详情'} onCancel={dismiss} footer={null} destroyOnHidden>
      {policy && <div className="biz-detail">
        <h3>{policy.product_name}</h3>
        <Descriptions column={1} size="small">
          <Descriptions.Item label="保单号">{policy.policy_number}</Descriptions.Item>
          <Descriptions.Item label="被保险人">{policy.insured_name || '未登记'}</Descriptions.Item>
          <Descriptions.Item label="保障期">{dateText(policy.effective_at)} 至 {policy.expires_at ? dateText(policy.expires_at) : '长期'}</Descriptions.Item>
          {!applying && <>
            <Descriptions.Item label="承保公司">{policy.insurer}</Descriptions.Item>
            <Descriptions.Item label="保障类型">{CATEGORY_LABELS[policy.category]}</Descriptions.Item>
            <Descriptions.Item label="投保人">{policy.holder_name || '未登记'}</Descriptions.Item>
            <Descriptions.Item label="保费">{money(policy.premium_amount)}</Descriptions.Item>
            <Descriptions.Item label="订单号">{policy.application_no || '—'}</Descriptions.Item>
          </>}
        </Descriptions>
        {/* Ai修改+2026-12-30 19:08+手动申请仍走原有业务接口 */}
        {applying ? <ClaimForm policy={policy} busy={busy} feedback={feedback} onSubmit={form => {
          void run(async () => {
            const result = await api.submit(form);
            toast.success('申请已提交，等待人工审核');
            change('claims', result.id);
          });
        }} /> : ['active','expired'].includes(policy.status) &&
          <Button type="primary" onClick={() => setApplying(true)}>申请理赔</Button>}
      </div>}
    </Modal>

    <Modal open={!!claim} title={reviewing ? '审核案件' : '理赔进度'} onCancel={dismiss} footer={null} destroyOnHidden>
      {claim && <div className="biz-detail">
        <div className="biz-title"><h3>{claim.product_name}</h3><Status value={claim.status} /></div>
        <Descriptions column={1} size="small">
          <Descriptions.Item label="案件号">{claim.claim_number || claim.id}</Descriptions.Item>
          <Descriptions.Item label="保单号">{claim.policy_number || '—'}</Descriptions.Item>
          <Descriptions.Item label="被保险人">{claim.insured_name || '未登记'}</Descriptions.Item>
          <Descriptions.Item label="出险日期">{claim.incident_date || '—'}</Descriptions.Item>
          <Descriptions.Item label="提交日期">{dateText(claim.submitted_at)}</Descriptions.Item>
          <Descriptions.Item label="申请金额">{money(claim.amount)}</Descriptions.Item>
          <Descriptions.Item label="事故经过">{claim.description}</Descriptions.Item>
          <Descriptions.Item label="证明材料">{claim.materials.length ? <div>{claim.materials.map(file =>
            <div key={file.id}><button className="biz-file" disabled={busy}
              onClick={() => void run(() => api.download(file, reviewKey))}>下载 {file.name}</button></div>)}</div> : '无附件'}</Descriptions.Item>
        </Descriptions>
        {claim.review_note && <Alert type={claim.status === 'approved' ? 'success' : 'warning'} showIcon
          message={'审核意见 · ' + claim.reviewer + ' · ' + dateText(claim.reviewed_at)} description={claim.review_note} />}
        {feedback}
        {reviewing && <Form<Opinion> layout="vertical" disabled={busy} onFinish={values => void run(async () => {
          await api.review(claim.id, values, reviewKey);
          toast.success('审核结果已保存');
          close();
          reload(v => v + 1);
        })}>
          <Form.Item name="reviewer" label="审核人" rules={[{ required: true, whitespace: true, message: '请填写审核人' }]}>
            <Input maxLength={80} /></Form.Item>
          <Form.Item name="action" label="审核决定" rules={[{ required: true, message: '请选择审核决定' }]}>
            <Radio.Group options={[{ label: '通过', value: 'approved' }, { label: '驳回', value: 'rejected' }]} />
          </Form.Item>
          <Form.Item name="note" label="审核意见" rules={[{ required: true, whitespace: true, message: '请填写审核意见' }]}>
            <Input.TextArea maxLength={500} rows={3} placeholder="说明审核依据，提交后无法更改" /></Form.Item>
          <Button block htmlType="submit" type="primary" loading={busy}>提交审核结果</Button>
        </Form>}
      </div>}
    </Modal>
  </div>;
}
