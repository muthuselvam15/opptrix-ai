import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { SubscriptionDetails } from '../api/types'

const PLANS = [
  {
    id: 'starter',
    name: 'Starter',
    price: '₹99',
    description: 'For a single shop or small business starting with lead research.',
    features: ['25 research credits', 'Lead scoring', 'Basic outreach drafts'],
  },
  {
    id: 'growth',
    name: 'Growth',
    price: '₹299',
    description: 'For small teams running regular local market research.',
    features: ['100 research credits', 'Advanced lead analysis', 'Unlimited outreach drafts'],
    featured: true,
  },
  {
    id: 'retail_pro',
    name: 'Retail Pro',
    price: '₹599',
    description: 'For growing retail businesses that need repeatable intelligence.',
    features: ['300 research credits', 'Priority processing', 'Team-ready exports'],
  },
] as const

type PlanId = (typeof PLANS)[number]['id']

function getCustomerId() {
  const key = 'opptrix_customer_id'
  const existing = localStorage.getItem(key)
  if (existing) return existing

  const generated = globalThis.crypto?.randomUUID?.()
    ?? `opptrix-${Date.now()}-${Math.random().toString(36).slice(2)}`
  localStorage.setItem(key, generated)
  return generated
}

export default function Subscriptions() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const [selected, setSelected] = useState<PlanId>('growth')
  const [customerId] = useState(getCustomerId)
  const [subscription, setSubscription] = useState<SubscriptionDetails>()
  const [subscriptionError, setSubscriptionError] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const paymentStatus = searchParams.get('payment')

  useEffect(() => {
    let active = true
    api.subscription(customerId)
      .then((details) => {
        if (!active) return
        setSubscription(details)
        setSubscriptionError('')
        const currentPlan = PLANS.find((plan) => plan.id === details.plan_id)
        if (currentPlan) setSelected(currentPlan.id)
      })
      .catch((err: unknown) => {
        if (!active) return
        setSubscriptionError(
          err instanceof Error ? err.message : 'Unable to load subscription details.',
        )
      })
    return () => {
      active = false
    }
  }, [customerId, paymentStatus])

  async function startCheckout() {
    setLoading(true)
    setError('')
    try {
      const checkout = await api.paytmCheckout(selected, customerId)
      if (checkout.demo) {
        setLoading(false)
        navigate(`/subscriptions?payment=demo&plan=${selected}`)
        return
      }
      const form = document.createElement('form')
      form.method = 'post'
      form.action = checkout.payment_url
      for (const [name, value] of Object.entries(checkout.params)) {
        const input = document.createElement('input')
        input.type = 'hidden'
        input.name = name
        input.value = value
        form.appendChild(input)
      }
      document.body.appendChild(form)
      form.submit()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start Paytm checkout.')
      setLoading(false)
    }
  }

  return (
    <main className="space-y-6 pb-8">
      <section className="rounded-2xl border border-[#999999] bg-[#A1BC98] p-6 sm:p-8">
        <p className="font-mono text-[10px] font-bold uppercase tracking-[0.25em] text-[#1E3317]">
          Paytm subscription checkout
        </p>
        <h1 className="mt-3 font-head text-3xl font-bold text-black sm:text-5xl">
          Choose your plan
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-[#222222]">
          Upgrade OPPTRIX AI with monthly research credits and secure Paytm checkout.
        </p>
      </section>

      {paymentStatus && (
        <div
          role="status"
          className={`rounded-xl border p-4 text-sm ${
            paymentStatus === 'success'
              ? 'border-[#006C46] bg-[#EBF2E8] text-[#006C46]'
              : paymentStatus === 'pending'
                ? 'border-[#9C6F00] bg-[#FFF3D6] text-[#9C6F00]'
                : paymentStatus === 'demo'
                ? 'border-[#999999] bg-white text-[#555555]'
                : 'border-[#BA1A1A] bg-[#FCE8E8] text-[#BA1A1A]'
          }`}
        >
          {paymentStatus === 'success'
            ? 'Your Paytm payment was verified successfully.'
            : paymentStatus === 'pending'
              ? 'Your payment is pending. We will update your subscription after Paytm confirms it.'
            : paymentStatus === 'demo'
              ? 'Demo checkout opened. Add Paytm merchant credentials to enable live payments.'
              : paymentStatus === 'cancelled'
                ? 'Your Paytm payment was cancelled. You can try again.'
                : 'Your Paytm payment could not be verified.'}
        </div>
      )}

      {subscriptionError && (
        <p role="alert" className="rounded-xl border border-[#BA1A1A] bg-[#FCE8E8] p-4 text-sm text-[#BA1A1A]">
          {subscriptionError}
        </p>
      )}

      {subscription?.active && (
        <section className="rounded-2xl border border-[#999999] bg-white p-5 sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="font-mono text-[10px] font-bold uppercase tracking-[0.2em] text-[#555555]">
                Current subscription
              </p>
              <h2 className="mt-2 font-head text-2xl font-bold text-black">
                {PLANS.find((plan) => plan.id === subscription.plan_id)?.name ?? subscription.plan_id}
              </h2>
              <p className="mt-2 text-sm text-[#555555]">
                Active until {new Date(subscription.expires_at ?? '').toLocaleDateString('en-IN')}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void startCheckout()}
              disabled={loading}
              className="rounded-lg border border-[#313E17] px-4 py-2 text-sm font-semibold text-[#313E17] hover:bg-[#EBF2E8]"
            >
              Renew now
            </button>
          </div>

          {subscription.renewal_history.length > 0 && (
            <div className="mt-5 border-t border-[#CCCCCC] pt-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#555555]">
                Renewal history
              </p>
              <ul className="mt-3 space-y-2">
                {subscription.renewal_history.slice(0, 3).map((item) => (
                  <li key={item.payment_order_id} className="flex justify-between gap-3 text-xs text-[#555555]">
                    <span>{item.renewal_type === 'initial' ? 'Initial activation' : 'Manual renewal'}</span>
                    <span>{new Date(item.renewed_at).toLocaleDateString('en-IN')} · ₹{item.amount}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      <section className="grid gap-5 lg:grid-cols-3">
        {PLANS.map((plan) => (
          <button
            key={plan.id}
            type="button"
            onClick={() => setSelected(plan.id)}
            className={`relative rounded-2xl border p-6 text-left transition ${
              selected === plan.id
                ? 'border-[#313E17] bg-[#EBF2E8] shadow-[0_8px_30px_rgba(49,62,23,0.12)]'
                : 'border-[#999999] bg-white hover:border-[#8AA880]'
            }`}
          >
            {'featured' in plan && plan.featured && (
              <span className="absolute right-4 top-4 rounded-full bg-[#313E17] px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-white">
                Popular
              </span>
            )}
            <p className="font-head text-xl font-bold text-black">{plan.name}</p>
            <p className="mt-4 font-head text-4xl font-bold text-[#313E17]">{plan.price}</p>
            <p className="mt-1 text-xs text-[#555555]">per month</p>
            <p className="mt-4 text-sm leading-6 text-[#555555]">{plan.description}</p>
            <ul className="mt-5 space-y-2 text-sm text-[#333333]">
              {plan.features.map((feature) => (
                <li key={feature}>✓ {feature}</li>
              ))}
            </ul>
          </button>
        ))}
      </section>

      {error && (
        <p role="alert" className="rounded-xl border border-[#BA1A1A] bg-[#FCE8E8] p-4 text-sm text-[#BA1A1A]">
          {error}
        </p>
      )}

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => void startCheckout()}
          disabled={loading}
          className="rounded-xl bg-[#313E17] px-6 py-4 text-sm font-semibold text-white transition hover:bg-[#1E3317] disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading
            ? 'Starting Paytm checkout…'
            : `${subscription?.active ? 'Renew with Paytm' : 'Pay with Paytm'} · ${PLANS.find((plan) => plan.id === selected)?.price}`}
        </button>
      </div>
    </main>
  )
}
