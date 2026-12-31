// Ai修改+2026-12-30 09:23：手动填写投保信息、下单和模拟支付
import { SafetyCertificateOutlined } from '@ant-design/icons';
import { Alert, Button, Checkbox, Descriptions, Form, Input, Result, Spin, Steps } from 'antd';
import { useEffect, useState } from 'react';
import { ApiError, listProducts } from './api';
import { business, money } from './business';
import type { Applicant, Order } from './business';
import type { AuthSession, Product } from './types';

interface ApplicationPageProps {
  session: AuthSession;
  onBack: () => void;
  onSessionExpired: () => void;
}

export function ApplicationPage({ session, onBack, onSessionExpired }: ApplicationPageProps) {
  const params = new URLSearchParams(window.location.search);
  const productId = Number(params.get('product_id'));
  const planId = params.get('plan_id');
  const itemId = params.get('item_id');
  const [product, setProduct] = useState<Product>();
  const [applicant, setApplicant] = useState<Applicant>();
  const [order, setOrder] = useState<Order>();
  const [policy, setPolicy] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [requestId] = useState(() => crypto.randomUUID());
  const api = business(session.user.id);

  useEffect(() => {
    const controller = new AbortController();
    listProducts('all', controller.signal).then(items => {
      const match = items.find(p => p.id === productId);
      if (match) setProduct(match);
      else setError('未找到可投保的产品，请返回首页重新选择');
    }).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [productId]);

  async function proceed(values?: Applicant) {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      if (order) {
        const result = await api.pay(order.id);
        setPolicy(result.id);
      } else if (values) {
        const { holder_name, insured_name, phone } = values;
        const info = { holder_name: holder_name.trim(), insured_name: insured_name.trim(), phone };
        const result = await api.apply({ ...info, product_id: productId, plan_id: planId,
          item_id: itemId, request_id: requestId });
        const created = (await api.orders()).find(row => row.id === result.id);
        if (!created) throw new Error('已下单，请前往我的订单继续操作');
        setApplicant(info);
        setOrder(created);
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onSessionExpired();
      else setError(e instanceof Error ? e.message : '操作失败');
    } finally {
      setBusy(false);
    }
  }

  return <div className="application-page">
    <header className="biz-header">
      <a href="/" className="brand"><SafetyCertificateOutlined className="brand__mark" /><strong>安心保</strong></a>
      <div><Button href="/business?tab=orders">我的订单</Button> <Button onClick={onBack}>{planId ? '返回顾问' : '返回首页'}</Button></div>
    </header>
    <main className="application-shell">
      {product && <section className="application-header">
        <span>{product.insurer}　/　模拟投保</span>
        <h1>{product.name}</h1>
        <p>演示保费 {money(product.min_premium)}，按产品最低保费计算。模拟保障期为一年，不进行真实核保或扣款。</p>
      </section>}
      <section className="application-flow">
        <Steps current={policy ? 2 : order ? 1 : 0} items={[{ title: '填写投保信息' }, { title: '确认订单并支付' }, { title: '保单已生成' }]} />
        {error && <Alert showIcon type="error" message={error} />}
        {!product && !error && <Spin />}
        {policy ? <Result status="success" title="模拟投保成功" subTitle="已生成演示保单，可在保单详情中申请理赔。"
          extra={<Button type="primary" href={'/business?tab=policies&id=' + policy}>查看我的保单</Button>} /> :
        order && applicant ? <div className="application-step-body">
          <Descriptions column={1} items={[
            { key: 'order', label: '订单编号', children: order.order_number },
            { key: 'a', label: '投保人', children: applicant.holder_name },
            { key: 'b', label: '被保险人', children: applicant.insured_name },
            { key: 'c', label: '联系电话', children: applicant.phone },
            { key: 'd', label: '订单金额', children: <b>{money(order.total_premium)}</b> },
          ]} />
          <div className="application-actions">
            <Button href="/business?tab=orders">稍后支付</Button>
            <Button type="primary" loading={busy} onClick={() => void proceed()}>确认模拟支付</Button>
          </div>
        </div> :
        product && <Form layout="vertical" onFinish={proceed} disabled={busy}>
          <div className="biz-names">
            <Form.Item name="holder_name" label="投保人姓名" rules={[{ required: true, whitespace: true, message: '请填写投保人' }]}>
              <Input maxLength={80} placeholder="例如 张小明" /></Form.Item>
            <Form.Item name="insured_name" label="被保险人姓名" rules={[{ required: true, whitespace: true, message: '请填写被保险人' }]}>
              <Input maxLength={80} placeholder="享受保障的人" /></Form.Item>
          </div>
          <Form.Item name="phone" label="被保险人手机号" rules={[{ required: true, pattern: /^1[0-9]{10}$/, message: '请填写 11 位演示手机号' }]}>
            <Input maxLength={11} inputMode="numeric" placeholder="仅使用虚构信息" /></Form.Item>
          <Form.Item name="confirm" valuePropName="checked" rules={[{ validator: (_, v) => v ? Promise.resolve() : Promise.reject(new Error('请先确认演示说明')) }]}>
            <Checkbox>我已核对信息，了解本次投保仅供学习，没有真实保障效力。</Checkbox>
          </Form.Item>
          <div className="application-actions"><Button type="primary" loading={busy} htmlType="submit">生成投保订单</Button></div>
        </Form>}
      </section>
    </main>
  </div>;
}
