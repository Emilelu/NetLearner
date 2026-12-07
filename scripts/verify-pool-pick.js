#!/usr/bin/env node
/**
 * 校验 CCNA 真题池能被 NetLearner 的抽题引擎正常使用：
 * 模拟卷 100 题 / 水平测试 20 题，检查题型、答案、图片路径。
 *
 * 用法: node test_pool.js [repo根目录]
 */
const fs = require('fs');
const path = require('path');

const repo = process.argv[2] || '.';
const engineSrc = fs.readFileSync(path.join(repo, 'assets/js/exam-engine.js'), 'utf8');
const ExamEngine = new Function(engineSrc + '\nreturn ExamEngine;')();

const poolPath = path.join(repo, 'questions/generated/ccna-dump-pool.json');
const pool = JSON.parse(fs.readFileSync(poolPath, 'utf8'));
const index = JSON.parse(fs.readFileSync(path.join(repo, 'questions/index.json'), 'utf8'));

const W = {
  'Network Fundamentals': 0.20, 'Network Access': 0.20, 'IP Connectivity': 0.25,
  'IP Services': 0.10, 'Security Fundamentals': 0.15, 'Automation': 0.10,
};

let fail = 0;
const bad = (m) => { console.log('  ❌ ' + m); fail++; };

// ---- 1. 池本身 ----
console.log(`池: ${pool.questions.length} 题, meta.totalQuestions=${pool._meta.totalQuestions}`);
const ids = new Set();
for (const q of pool.questions) {
  if (ids.has(q.id)) bad(`重复 id ${q.id}`);
  ids.add(q.id);
  if (!q.variants || !q.variants.length) bad(`${q.id} 无 variant`);
  const v = q.variants[0];
  if (!v.text) bad(`${q.id} 题干为空`);
  if (!Array.isArray(v.options) || v.options.length < 2) bad(`${q.id} 选项异常`);
  const ansLen = v.answer.split(',').length;
  if (q.type === 'single' && ansLen !== 1) bad(`${q.id} single 但答案 ${v.answer}`);
  if (q.type === 'multiple' && ansLen < 2) bad(`${q.id} multiple 但答案 ${v.answer}`);
  for (const a of v.answer.split(',')) {
    if (!v.options.some(o => o.startsWith(a + '.'))) bad(`${q.id} 答案 ${a} 不在选项里`);
  }
  if (q.image && !fs.existsSync(path.join(repo, q.image))) bad(`${q.id} 图片缺失 ${q.image}`);
}
const withImg = pool.questions.filter(q => q.image).length;
console.log(`  唯一 id ${ids.size}, 带图 ${withImg}`);

// ---- 2. 引擎抽题 ----
for (const [label, count, tw] of [
  ['模拟卷', 100, ExamEngine.TYPE_WEIGHTINGS.CCNA],
  ['水平测试', 20, ExamEngine.LEVEL_TEST_WEIGHTINGS.CCNA],
]) {
  const qs = ExamEngine.pickFromPool(pool.questions, count, W, tw);
  const uniq = new Set(qs.map(q => q.id));
  console.log(`${label}: 抽到 ${qs.length} 题, 唯一 ${uniq.size}`);
  if (qs.length !== count) bad(`${label} 只抽到 ${qs.length}/${count} 题`);
  if (uniq.size !== qs.length) bad(`${label} 有重复题`);
  const missingText = qs.filter(q => !q.text || !q.options);
  if (missingText.length) bad(`${label} 有 ${missingText.length} 题缺 text/options`);
  const typeCount = {};
  qs.forEach(q => { typeCount[q.type] = (typeCount[q.type] || 0) + 1; });
  console.log('  题型分布:', typeCount);
  // 图片题能否被抽到
  console.log('  带图题:', qs.filter(q => q.image).length);
  // 抽样打印
  const s = qs[0];
  console.log(`  样例 ${s.id} [${s.type}] ${String(s.text).slice(0, 70).replace(/<br>/g, ' ')}...`);
}

// ---- 3. index.json 指向存在 ----
for (const e of index.exams) {
  if (!e.poolFile) continue;
  const f = path.join(repo, 'questions/generated', e.poolFile + '.json');
  if (!fs.existsSync(f)) bad(`index 引用了不存在的池 ${e.poolFile}`);
}
console.log(`index: ${index.exams.length} 个考试, version ${index.version}`);

console.log(fail === 0 ? '\n🎉 全部通过' : `\n💥 ${fail} 个问题`);
process.exit(fail === 0 ? 0 : 1);
