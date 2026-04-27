#!/usr/bin/env node
import { Command } from 'commander';
import { chat } from './commands/chat.js';
import { createTask, runTask, taskStatus, taskEvents, replayTask, retryTask, cancelTask } from './commands/task.js';
import { searchMemories, listMemories } from './commands/memory.js';
import { listSkills, rollbackSkill } from './commands/skill.js';
import { listApprovals, approveApproval, rejectApproval } from './commands/approval.js';
import { dryRunRollback, executeRollback } from './commands/rollback.js';
import { login, logout, whoami } from './commands/auth.js';

async function promptPassword(): Promise<string> {
  if (!process.stdin.isTTY) {
    const readline = await import('node:readline');
    const rl = readline.createInterface({
      input: process.stdin,
      output: process.stdout,
    });
    return new Promise((resolve) => {
      rl.question('Password: ', (answer) => {
        rl.close();
        resolve(answer);
      });
    });
  }

  const readline = await import('node:readline');
  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  return new Promise((resolve) => {
    const stdin = process.stdin;
    const stdout = process.stdout;

    stdout.write('Password: ');
    stdin.setRawMode(true);
    stdin.resume();
    stdin.setEncoding('utf8');

    let password = '';
    const onData = (char: string) => {
      if (char === '\n' || char === '\r' || char === '\u0004') {
        stdin.setRawMode(false);
        stdin.pause();
        stdin.removeListener('data', onData);
        rl.close();
        stdout.write('\n');
        resolve(password);
        return;
      }
      if (char === '\u0003') {
        process.exit(0);
      }
      if (char === '\u007f') {
        // Backspace
        if (password.length > 0) {
          password = password.slice(0, -1);
          stdout.write('\b \b');
        }
        return;
      }
      password += char;
      stdout.write('*');
    };

    stdin.on('data', onData);
  });
}

const program = new Command();
program.name('agent').description('Enterprise Agent CLI').version('0.2.0');

program
  .command('login <email>')
  .description('Log in to the Enterprise Agent API')
  .option('-p, --password <password>', 'Password')
  .action(async (email: string, options: { password?: string }) => {
    let password = options.password;
    if (!password) {
      password = await promptPassword();
    }
    await login(email, password);
  });

program
  .command('logout')
  .description('Log out and remove stored token')
  .action(async () => {
    logout();
  });

program
  .command('whoami')
  .description('Show current user')
  .action(async () => {
    await whoami();
  });

program
  .command('chat')
  .description('Start an interactive chat session')
  .option('-s, --session <id>', 'Resume existing session')
  .action(async (options) => {
    await chat(options.session);
  });

const taskCmd = program.command('task').description('Task management');

taskCmd
  .command('create <title>')
  .description('Create a new task')
  .option('-s, --session <id>', 'Link to session')
  .option('-p, --priority <level>', 'Task priority (low|medium|high|critical)', 'medium')
  .action(async (title, options) => {
    await createTask(title, options);
  });

taskCmd
  .command('run <taskId>')
  .description('Execute a task')
  .action(async (taskId) => {
    await runTask(taskId);
  });

taskCmd
  .command('status <taskId>')
  .description('Check task status')
  .action(async (taskId) => {
    await taskStatus(taskId);
  });

taskCmd
  .command('events <taskId>')
  .description('List task events')
  .action(async (taskId) => {
    await taskEvents(taskId);
  });

taskCmd
  .command('replay <taskId>')
  .description('Replay task timeline')
  .action(async (taskId) => {
    await replayTask(taskId);
  });

taskCmd
  .command('retry <taskId>')
  .description('Retry a failed task')
  .action(async (taskId) => {
    await retryTask(taskId);
  });

taskCmd
  .command('cancel <taskId>')
  .description('Cancel a task')
  .action(async (taskId) => {
    await cancelTask(taskId);
  });

const memoryCmd = program.command('memory').description('Memory management');

memoryCmd
  .command('search <query>')
  .description('Search memories')
  .action(async (query) => {
    await searchMemories(query);
  });

memoryCmd
  .command('list')
  .description('List all memories')
  .action(async () => {
    await listMemories();
  });

const skillCmd = program.command('skill').description('Skill management');

skillCmd
  .command('list')
  .description('List all skills')
  .action(async () => {
    await listSkills();
  });

skillCmd
  .command('rollback <skillId> [targetVersion]')
  .description('Rollback a skill to a target version')
  .action(async (skillId, targetVersion) => {
    await rollbackSkill(skillId, targetVersion);
  });

program
  .command('approvals')
  .description('List pending approvals')
  .action(async () => {
    await listApprovals();
  });

program
  .command('approve <approvalId>')
  .description('Approve a pending approval')
  .option('-r, --reason <reason>', 'Approval reason')
  .action(async (approvalId, options) => {
    await approveApproval(approvalId, options.reason);
  });

program
  .command('reject <approvalId>')
  .description('Reject a pending approval')
  .option('-r, --reason <reason>', 'Rejection reason')
  .action(async (approvalId, options) => {
    await rejectApproval(approvalId, options.reason);
  });

const rollbackCmd = program.command('rollback').description('Rollback management');

rollbackCmd
  .command('dry-run <planId>')
  .description('Dry-run a rollback plan')
  .action(async (planId) => {
    await dryRunRollback(planId);
  });

rollbackCmd
  .command('execute <planId>')
  .description('Execute a rollback plan')
  .action(async (planId) => {
    await executeRollback(planId);
  });

program.parse();
