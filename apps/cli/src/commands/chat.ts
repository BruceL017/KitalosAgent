import { apiFetch } from '../client.js';

export async function chat(sessionId?: string) {
  // Ensure session exists
  let session: any;
  if (sessionId) {
    session = await apiFetch(`/api/sessions/${sessionId}`);
    console.log(`Connected to session #${sessionId}: ${session.title}`);
  } else {
    session = await apiFetch('/api/sessions', {
      method: 'POST',
      body: JSON.stringify({ title: 'CLI Chat Session' }),
    });
    console.log(`Created session #${session.id}: ${session.title}`);
  }

  const readline = (await import('node:readline')).createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  const ask = (prompt: string): Promise<string> =>
    new Promise((resolve) => readline.question(prompt, resolve));

  console.log('Type your message (empty line to send, /task to create task, /quit to exit):');

  while (true) {
    const lines: string[] = [];
    while (true) {
      const line = await ask('> ');
      if (line === '/quit') {
        readline.close();
        return;
      }
      if (line === '/task') {
        const title = await ask('Task title: ');
        const task = await apiFetch(`/api/sessions/${session.id}/tasks`, {
          method: 'POST',
          body: JSON.stringify({
            title,
            goal: { objective: title },
            priority: 'medium',
          }),
        });
        console.log(`Created task #${task.id}: ${task.title}`);
        // Auto execute
        const { agentFetch } = await import('../client.js');
        await agentFetch(`/api/tasks/${task.id}/execute`, { method: 'POST' });
        console.log(`Task #${task.id} queued for execution`);
        break;
      }
      if (line === '') break;
      lines.push(line);
    }

    if (lines.length === 0) continue;
    const content = lines.join('\n');

    // Save user message
    await apiFetch(`/api/sessions/${session.id}/messages`, {
      method: 'POST',
      body: JSON.stringify({ role: 'user', content }),
    });

    // Create a task from the message
    const task = await apiFetch(`/api/sessions/${session.id}/tasks`, {
      method: 'POST',
      body: JSON.stringify({
        title: content.slice(0, 80),
        goal: { objective: content },
        priority: 'medium',
      }),
    });

    const { agentFetch } = await import('../client.js');
    await agentFetch(`/api/tasks/${task.id}/execute`, { method: 'POST' });
    console.log(`Task #${task.id} created and queued. Use 'agent task status ${task.id}' to check.`);

    // Save assistant ack
    await apiFetch(`/api/sessions/${session.id}/messages`, {
      method: 'POST',
      body: JSON.stringify({
        role: 'assistant',
        content: `Task #${task.id} created and queued for execution.`,
      }),
    });
  }
}
