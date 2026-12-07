// 校验 lab 题型能进池、带齐实验文件与任务清单，并按引擎规则评分
const fs = require('fs');
const path = require('path');
const engineSrc = fs.readFileSync(path.join(__dirname, '..', 'assets', 'js', 'exam-engine.js'), 'utf8');
const ExamEngine = new Function(engineSrc + '\nreturn ExamEngine;')();
const pool = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'questions', 'generated', 'ccna-full-pool.json'), 'utf8')).questions;
const w = { 'Network Fundamentals': 0.2, 'Network Access': 0.2, 'IP Connectivity': 0.25, 'IP Services': 0.1, 'Security Fundamentals': 0.15, 'Automation': 0.1 };
const picked = ExamEngine.pickFromPool(pool, 100, w, ExamEngine.TYPE_WEIGHTINGS['CCNA']);
const cnt = {};
picked.forEach(q => { const t = q.type || 'single'; cnt[t] = (cnt[t] || 0) + 1; });
console.log('pick100 types:', cnt);
const labs = picked.filter(q => q.type === 'lab');
console.log('lab picked:', labs.length);
labs.forEach(q => {
  const okFile = !!q.labFile && fs.existsSync(path.join(__dirname, '..', q.labFile));
  console.log('  lab', q.id, 'file ok:', okFile, 'tasks:', (q.labTasks || []).length, 'answer:', q.answer);
  if (!okFile || !(q.labTasks || []).length) process.exitCode = 1;
});
const e = new ExamEngine({ questions: [] });
const sample = pool.find(q => q.type === 'lab');
const flat = { ...sample, answer: 'done', type: 'lab' };
console.log('grade done ->', e._isCorrect(flat, 'done'), '| grade empty ->', e._isCorrect(flat, ''));
if (!e._isCorrect(flat, 'done') || e._isCorrect(flat, '')) process.exitCode = 1;
