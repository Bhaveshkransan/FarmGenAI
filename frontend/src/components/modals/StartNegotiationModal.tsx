import { useState, useEffect, useMemo } from 'react';
import {
  X,
  Bot,
  Sprout,
  Truck,
  Warehouse,
  Factory,
  AlertTriangle,
  ArrowRight,
  Lock,
  Loader2,
  MapPin,
  Package,
} from 'lucide-react';

export interface SelectedServicesConfig {
  farmer_matching: boolean;
  transport: boolean;
  warehouse: boolean;
  processor: boolean;
}

export interface StartNegotiationConfirmPayload {
  selected_services: SelectedServicesConfig;
  workflow_mode: 'MULTI_AGENT' | 'SINGLE_AGENT';
  self_arranged_produce?: { source: string; unit_price?: number };
  self_arranged_transport?: { provider: string; notes?: string };
}

interface StartNegotiationModalProps {
  isOpen: boolean;
  listing: any | null;
  isSubmitting: boolean;
  onClose: () => void;
  onConfirm: (payload: StartNegotiationConfirmPayload) => void;
}

export default function StartNegotiationModal({
  isOpen,
  listing,
  isSubmitting,
  onClose,
  onConfirm,
}: StartNegotiationModalProps) {
  const [services, setServices] = useState<SelectedServicesConfig>({
    farmer_matching: true,
    transport: false,
    warehouse: false,
    processor: false,
  });
  const [selfProduceSource, setSelfProduceSource] = useState('');
  const [selfProducePrice, setSelfProducePrice] = useState('');
  const [selfTransportProvider, setSelfTransportProvider] = useState('');
  const [selfTransportNotes, setSelfTransportNotes] = useState('');

  // Reset from the actual saved listing whenever modal opens for a listing
  useEffect(() => {
    if (!isOpen || !listing) return;
    const saved = listing.selected_services || {};
    setServices({
      farmer_matching: saved.farmer_matching !== undefined ? Boolean(saved.farmer_matching) : true,
      transport: saved.transport === true || saved.transport_needed === true,
      warehouse: saved.warehouse === true || saved.warehouse_needed === true,
      processor: saved.processor === true || saved.processing === true,
    });
    setSelfProduceSource('');
    setSelfProducePrice('');
    setSelfTransportProvider('');
    setSelfTransportNotes('');
  }, [isOpen, listing]);

  const activeWorkflowSteps = useMemo(() => {
    const steps: string[] = ['Buyer Agent'];
    if (services.farmer_matching) steps.push('Farmer Agent');
    if (services.transport) steps.push('Transport Agent');
    if (services.warehouse) steps.push('Warehouse Agent');
    if (services.processor) steps.push('Processor Agent');
    return steps;
  }, [services]);

  const selectedCount = useMemo(
    () =>
      (services.farmer_matching ? 1 : 0) +
      (services.transport ? 1 : 0) +
      (services.warehouse ? 1 : 0) +
      (services.processor ? 1 : 0),
    [services]
  );

  const needsFarmerWarning = !services.farmer_matching;
  const needsTransportWarning =
    !services.transport && (services.farmer_matching || services.warehouse || services.processor);

  if (!isOpen || !listing) return null;

  const targetP = listing.target_price || listing.min_price || 0;
  const maxP = listing.max_price || listing.reservation_price || listing.maxBudget || targetP;

  const handleConfirm = () => {
    if (isSubmitting || selectedCount === 0) return;
    const payload: StartNegotiationConfirmPayload = {
      selected_services: {
        farmer_matching: Boolean(services.farmer_matching),
        transport: Boolean(services.transport),
        warehouse: Boolean(services.warehouse),
        processor: Boolean(services.processor),
      },
      workflow_mode: selectedCount > 1 ? 'MULTI_AGENT' : 'SINGLE_AGENT',
    };
    if (!services.farmer_matching && selfProduceSource.trim()) {
      payload.self_arranged_produce = {
        source: selfProduceSource.trim(),
        unit_price: selfProducePrice ? Number(selfProducePrice) : undefined,
      };
    }
    if (!services.transport && selfTransportProvider.trim()) {
      payload.self_arranged_transport = {
        provider: selfTransportProvider.trim(),
        notes: selfTransportNotes.trim() || undefined,
      };
    }
    onConfirm(payload);
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={() => !isSubmitting && onClose()}
    >
      <div
        className="bg-white w-full max-w-xl rounded-2xl shadow-2xl border border-slate-200 overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="p-5 bg-slate-50 border-b border-slate-100 flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-emerald-600 text-white rounded-xl shadow-sm">
              <Bot size={20} />
            </div>
            <div>
              <h2 className="text-base font-extrabold text-slate-900">Configure Agents Before Starting</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Choose which agents execute for this procurement listing. Deselected agents stay inactive.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 rounded-lg transition cursor-pointer disabled:opacity-40"
          >
            <X size={18} />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-5 max-h-[75vh] overflow-y-auto">
          {/* Saved Listing Summary */}
          <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200/80 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <span className="text-[10px] text-slate-400 font-semibold uppercase block">Crop &amp; Grade</span>
              <span className="font-bold text-slate-900">{listing.crop}</span>
              <span className="text-[11px] text-slate-500 block">{listing.quality_grade || listing.quality || 'Grade A'}</span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400 font-semibold uppercase block">Quantity</span>
              <span className="font-bold text-slate-900 flex items-center gap-1">
                <Package size={12} className="text-emerald-600" />
                {Number(listing.quantity || 0).toLocaleString()} kg
              </span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400 font-semibold uppercase block">Target / Max</span>
              <span className="font-bold text-emerald-700">₹{targetP}/kg</span>
              <span className="text-[11px] text-slate-500 block">Max ₹{maxP}/kg</span>
            </div>
            <div>
              <span className="text-[10px] text-slate-400 font-semibold uppercase block">Destination</span>
              <span className="font-semibold text-slate-800 flex items-start gap-1">
                <MapPin size={12} className="text-blue-600 shrink-0 mt-0.5" />
                <span className="truncate">{listing.location || listing.delivery_location || 'Maharashtra'}</span>
              </span>
            </div>
          </div>

          {/* Required Coordinator */}
          <div className="p-3 rounded-xl border border-emerald-200 bg-emerald-50/70 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Bot size={18} className="text-emerald-700" />
              <div>
                <div className="text-xs font-extrabold text-emerald-950">Buyer Agent (Coordinator)</div>
                <div className="text-[11px] text-emerald-800/80">Enforces budget limits, validates offers, and orchestrates selected agents.</div>
              </div>
            </div>
            <span className="px-2 py-0.5 bg-emerald-700 text-white text-[10px] font-bold rounded-full flex items-center gap-1">
              <Lock size={10} /> Required
            </span>
          </div>

          {/* Independent Agent Toggles */}
          <div className="space-y-2">
            <div className="text-xs font-bold text-slate-700">Select Stakeholder Agents</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {[
                { key: 'farmer_matching' as const, label: 'Farmer Agent', desc: 'Discover & negotiate produce lots', icon: Sprout, color: 'emerald' },
                { key: 'transport' as const, label: 'Transport Agent', desc: 'Evaluate carriers & freight quotes', icon: Truck, color: 'blue' },
                { key: 'warehouse' as const, label: 'Warehouse Agent', desc: 'Check storage capacity & tariffs', icon: Warehouse, color: 'purple' },
                { key: 'processor' as const, label: 'Processor Agent', desc: 'Evaluate processing & intake', icon: Factory, color: 'indigo' },
              ].map((item) => {
                const Icon = item.icon;
                const checked = services[item.key];
                return (
                  <label
                    key={item.key}
                    className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer transition select-none ${
                      checked
                        ? 'border-emerald-500 bg-emerald-50/40 ring-1 ring-emerald-500/20'
                        : 'border-slate-200 bg-white hover:bg-slate-50'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) => setServices((prev) => ({ ...prev, [item.key]: e.target.checked }))}
                      className="mt-0.5 accent-emerald-600 h-4 w-4 rounded cursor-pointer"
                    />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-1.5 text-xs font-bold text-slate-900">
                        <Icon size={14} className={checked ? 'text-emerald-700' : 'text-slate-400'} />
                        {item.label}
                      </div>
                      <p className="text-[11px] text-slate-500 mt-0.5">{item.desc}</p>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Dependency Warnings */}
          {needsFarmerWarning && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl space-y-2 text-xs">
              <div className="flex items-start gap-2 text-amber-900 font-bold">
                <AlertTriangle size={15} className="shrink-0 mt-0.5 text-amber-600" />
                Farmer Agent is deselected — provide self-supplied produce info if downstream agents need stock details.
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input
                  type="text"
                  placeholder="Self-supplied source / lot ID (optional)"
                  value={selfProduceSource}
                  onChange={(e) => setSelfProduceSource(e.target.value)}
                  className="px-2.5 py-1.5 text-xs bg-white border border-amber-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-amber-400"
                />
                <input
                  type="number"
                  placeholder="Unit value ₹/kg (optional)"
                  value={selfProducePrice}
                  onChange={(e) => setSelfProducePrice(e.target.value)}
                  className="px-2.5 py-1.5 text-xs bg-white border border-amber-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-amber-400"
                />
              </div>
            </div>
          )}

          {needsTransportWarning && (
            <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl space-y-2 text-xs">
              <div className="flex items-start gap-2 text-blue-900 font-bold">
                <AlertTriangle size={15} className="shrink-0 mt-0.5 text-blue-600" />
                Transport Agent is deselected — logistics will remain inactive. Add self-arranged transport details if physical movement is required.
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input
                  type="text"
                  placeholder="Self-arranged carrier / own fleet (optional)"
                  value={selfTransportProvider}
                  onChange={(e) => setSelfTransportProvider(e.target.value)}
                  className="px-2.5 py-1.5 text-xs bg-white border border-blue-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400"
                />
                <input
                  type="text"
                  placeholder="Vehicle / schedule note (optional)"
                  value={selfTransportNotes}
                  onChange={(e) => setSelfTransportNotes(e.target.value)}
                  className="px-2.5 py-1.5 text-xs bg-white border border-blue-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400"
                />
              </div>
            </div>
          )}

          {selectedCount === 0 && (
            <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs font-semibold text-rose-700">
              Select at least one stakeholder agent (Farmer, Transport, Warehouse, or Processor) to start procurement.
            </div>
          )}

          {/* Workflow Preview */}
          <div className="p-3 bg-slate-900 rounded-xl text-white">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-400 mb-2">
              Selected Workflow Preview
            </div>
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              {activeWorkflowSteps.map((step, idx) => (
                <span key={step} className="inline-flex items-center gap-1.5">
                  <span className="px-2.5 py-1 bg-emerald-600/30 border border-emerald-400/40 text-emerald-100 rounded-lg font-semibold">
                    {step}
                  </span>
                  {idx < activeWorkflowSteps.length - 1 && <ArrowRight size={12} className="text-slate-400" />}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="p-4 bg-slate-50 border-t border-slate-100 flex items-center justify-end gap-2.5">
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="px-4 py-2 text-xs font-bold text-slate-600 hover:text-slate-900 hover:bg-slate-200/70 rounded-xl transition cursor-pointer disabled:opacity-40"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={isSubmitting || selectedCount === 0}
            className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl shadow-sm transition inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isSubmitting ? <Loader2 size={14} className="animate-spin" /> : null}
            {isSubmitting ? 'Starting...' : 'Confirm & Start Negotiation'}
          </button>
        </div>
      </div>
    </div>
  );
}
