import { apiFetch } from '../client.js';

export async function listApprovals() {
  const approvals = await apiFetch('/api/approvals/pending');
  console.log(`Pending approvals (${approvals.length}):`);
  for (const a of approvals) {
    console.log(`  #${a.id} | task: ${a.task_title} | type: ${a.approval_type} | ${a.created_at}`);
  }
}

export async function approveApproval(approvalId: string, reason?: string) {
  const result = await apiFetch(`/api/approvals/${approvalId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ reason: reason || 'Approved via CLI' }),
  });
  console.log(`Approval #${approvalId} approved: ${result.status}`);
}

export async function rejectApproval(approvalId: string, reason?: string) {
  const result = await apiFetch(`/api/approvals/${approvalId}/reject`, {
    method: 'POST',
    body: JSON.stringify({ reason: reason || 'Rejected via CLI' }),
  });
  console.log(`Approval #${approvalId} rejected: ${result.status}`);
}
