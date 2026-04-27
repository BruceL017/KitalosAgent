import { apiFetch, agentFetch } from '../client.js';

export async function createTask(title: string, options: { session?: string; priority?: string }) {
  const body: any = {
    title,
    goal: { objective: title },
    priority: options.priority || 'medium',
  };

  let task: any;
  if (options.session) {
    task = await apiFetch(`/api/sessions/${options.session}/tasks`, {
      method: 'POST',
      body: JSON.stringify(body),
    });
  } else {
    task = await apiFetch('/api/tasks', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  console.log(`Created task #${task.id}: ${task.title}`);
  return task;
}

export async function runTask(taskId: string) {
  const result = await agentFetch(`/api/tasks/${taskId}/execute`, { method: 'POST' });
  console.log(`Task ${taskId}: ${result.status}`);
}

export async function taskStatus(taskId: string) {
  const task = await apiFetch(`/api/tasks/${taskId}`);
  console.log(`Task #${task.id}: ${task.status}`);
  console.log(`  Title: ${task.title}`);
  console.log(`  State: ${task.current_state}`);
  console.log(`  Priority: ${task.priority}`);
  console.log(`  Created: ${task.created_at}`);
  if (task.result && Object.keys(task.result).length > 0) {
    console.log(`  Result: ${JSON.stringify(task.result, null, 2).slice(0, 500)}`);
  }
}

export async function taskEvents(taskId: string) {
  const events = await apiFetch(`/api/events/task/${taskId}`);
  console.log(`Events for task #${taskId} (${events.length} total):`);
  for (const ev of events) {
    console.log(`  [${ev.sequence_number}] ${ev.event_type} — ${new Date(ev.created_at).toISOString()}`);
  }
}

export async function replayTask(taskId: string) {
  const replay = await apiFetch(`/api/events/replay/${taskId}`);
  console.log(`Replay for task #${taskId} — ${replay.total_events} events`);
  for (const ev of replay.events) {
    const payload = JSON.stringify(ev.payload).slice(0, 120);
    console.log(`  [${ev.sequence_number}] ${ev.event_type} — ${payload}`);
  }
}

export async function retryTask(taskId: string) {
  const result = await agentFetch(`/api/tasks/${taskId}/execute`, { method: 'POST' });
  console.log(`Task ${taskId} retry queued: ${result.status}`);
}

export async function cancelTask(taskId: string) {
  const result = await agentFetch(`/api/tasks/${taskId}/cancel`, { method: 'POST' });
  console.log(`Task ${taskId} cancel: ${result.status}`);
}
