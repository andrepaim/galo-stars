import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { after, before, beforeEach, test } from 'node:test';
import { assertFails, assertSucceeds, initializeTestEnvironment } from '@firebase/rules-unit-testing';
import {
  collection, doc, getDocFromServer, getDocsFromServer, serverTimestamp, setDoc, setLogLevel,
  Timestamp, updateDoc, writeBatch,
} from 'firebase/firestore';

const family = 'families/galo';
const today = `${family}/views/today`;
const catalog = id => `${family}/rewardCatalog/${id}`;
const request = id => `${family}/rewardRequests/${id}`;
const history = id => `${family}/rewardRequestHistory/${id}`;
const ledger = id => `${family}/rewardLedger/${id}`;
const refund = id => `${family}/rewardRefunds/${id}`;
const pointer = `${family}/private/rewardApproval`;
const offer = { name: 'Escolher o filme', emoji: '🎬', description: 'Para a família', starCost: 7 };
const item = { ...offer, archived: false, revision: 1 };
const google = { email_verified: true, firebase: { sign_in_provider: 'google.com' } };
let env;

function client(uid) {
  return env.authenticatedContext(uid, google).firestore();
}

function read(db, path) {
  return getDocFromServer(doc(db, path));
}

function seed(documents) {
  return env.withSecurityRulesDisabled(async context => {
    const db = context.firestore();
    const batch = writeBatch(db);
    for (const [path, value] of Object.entries(documents)) batch.set(doc(db, path), value);
    await batch.commit();
  });
}

function redeem(db, rewardId, requestId, details = offer) {
  return setDoc(doc(db, request(rewardId)), redemption(requestId, details));
}

function redemption(requestId, details = offer) {
  return {
    status: 'pending', requestedBy: 'child', requestId, requestedAt: serverTimestamp(), offer: details,
  };
}

function reviewFields(uid, status) {
  return { status, reviewedBy: uid, reviewedAt: serverTimestamp() };
}

function approvals(db, uid, rewardId, requestId, { stars = 7, balance = 3, omit, ledgerFields, todayFields, inventory } = {}) {
  const batch = writeBatch(db);
  if (omit !== 'review') batch.update(doc(db, request(rewardId)), reviewFields(uid, 'approved'));
  if (omit !== 'ledger') batch.set(doc(db, ledger(requestId)), {
    rewardId, requestId, stars, reviewedBy: uid, createdAt: serverTimestamp(), ...ledgerFields,
  });
  if (omit !== 'pointer') batch.set(doc(db, pointer), { rewardId, requestId });
  if (omit !== 'balance') batch.update(doc(db, today), { starBalance: balance, ...todayFields });
  if (inventory) batch.update(doc(db, catalog(rewardId)), inventory);
  return batch;
}

function refunds(db, uid, rewardId, requestId, { stars = 7, balance = 10, omit, inventory } = {}) {
  const batch = writeBatch(db);
  if (omit !== 'review') batch.update(doc(db, request(rewardId)), {
    status: 'refunded', refundedBy: uid, refundedAt: serverTimestamp(),
  });
  if (omit !== 'receipt') batch.set(doc(db, refund(requestId)), {
    rewardId, requestId, stars, refundedBy: uid, createdAt: serverTimestamp(),
  });
  if (omit !== 'pointer') batch.set(doc(db, pointer), { rewardId, requestId, kind: 'refund' });
  if (omit !== 'balance') batch.update(doc(db, today), { starBalance: balance });
  if (inventory) batch.update(doc(db, catalog(rewardId)), inventory);
  return batch;
}

function repeat(db, rewardId, prior, requestId, changes = {}) {
  const batch = writeBatch(db);
  batch.set(doc(db, history(prior.requestId)), { ...prior, rewardId, ...changes });
  batch.set(doc(db, request(rewardId)), redemption(requestId));
  return batch.commit();
}

before(async () => {
  assert.ok(process.env.FIRESTORE_EMULATOR_HOST, 'Run npm run test:emulator');
  setLogLevel('silent');
  env = await initializeTestEnvironment({ projectId: 'demo-galo-spark', firestore: {
    rules: await readFile(new URL('../firestore.rules', import.meta.url), 'utf8'),
  } });
});

beforeEach(async () => {
  await env.clearFirestore();
  await seed({
    'memberships/child': { active: true, familyId: 'galo' },
    'memberships/parent': { active: true, familyId: 'galo' },
    'memberships/second-parent': { active: true, familyId: 'galo' },
    'memberships/other': { active: true, familyId: 'another' },
    [`${family}/reviewers/parent`]: { active: true },
    [`${family}/reviewers/second-parent`]: { active: true },
    [`${family}/reviewers/other`]: { active: true },
    [today]: { childName: 'Galo', starBalance: 10, tasks: [] },
    [catalog('film')]: item,
    [catalog('popcorn')]: item,
    [`${family}/rewardOffers/legacy`]: { starCost: 4 },
  });
});

after(async () => { await env?.cleanup(); });

test('only active family reviewers can set prices, edit or archive catalog entries', async () => {
  const parent = client('parent');
  const child = client('child');
  const other = client('other');
  await assertFails(setDoc(doc(child, catalog('ice')), item));
  await assertFails(setDoc(doc(other, catalog('ice')), item));
  for (const fields of [{ starCost: 0 }, { starCost: 1.5 }, { starCost: 1_000_001 }, { revision: 2 },
    { name: ' ' }, { description: 'a'.repeat(281) }, { archived: true }, { secret: true }]) {
    await assertFails(setDoc(doc(parent, catalog('ice')), { ...item, ...fields }));
  }
  await assertSucceeds(setDoc(doc(parent, catalog('ice')), item));
  await assertSucceeds(getDocsFromServer(collection(child, `${family}/rewardCatalog`)));
  await assertFails(getDocsFromServer(collection(other, `${family}/rewardCatalog`)));
  await assertFails(updateDoc(doc(parent, catalog('ice')), { starCost: 8, revision: 1 }));
  await assertSucceeds(updateDoc(doc(parent, catalog('ice')), { starCost: 8, revision: 2 }));
  await assertSucceeds(updateDoc(doc(parent, catalog('ice')), { archived: true, revision: 3 }));
  await assertFails(redeem(child, 'ice', randomUUID(), { ...offer, starCost: 8 }));
  await assertSucceeds(setDoc(doc(parent, catalog('legacy')), { ...item, archived: true, starCost: 4 }));
  await assertSucceeds(updateDoc(doc(parent, catalog('popcorn')), { stock: 2, revision: 2 }));
  await assertFails(setDoc(doc(parent, catalog('popcorn')), { ...item, revision: 3 }));
  await assertSucceeds(setDoc(doc(parent, catalog('popcorn')), { ...item, stock: null, revision: 3 }));
  await seed({ [`${family}/reviewers/parent`]: { active: false } });
  await assertFails(updateDoc(doc(parent, catalog('ice')), { starCost: 9, revision: 4 }));
});

test('requests capture the current offer, and edits cannot change the price of a pending request', async () => {
  const parent = client('parent');
  const child = client('child');
  const id = randomUUID();
  await assertFails(redeem(child, 'film', id, { ...offer, starCost: 1 }));
  await assertFails(redeem(child, 'film', id, { ...offer, name: 'Outra coisa' }));
  await assertFails(redeem(child, 'unknown', id));
  await assertSucceeds(redeem(child, 'film', id));
  assert.equal((await read(child, today)).get('starBalance'), 10);
  await assertFails(redeem(child, 'film', randomUUID()));
  await assertFails(getDocsFromServer(collection(child, `${family}/rewardRequests`)));
  await assertSucceeds(getDocsFromServer(collection(parent, `${family}/rewardRequests`)));
  await assertSucceeds(updateDoc(doc(parent, catalog('film')), { name: 'Novo filme', starCost: 11, archived: true, revision: 2 }));
  for (const omit of ['review', 'ledger', 'pointer', 'balance']) {
    await assertFails(approvals(parent, 'parent', 'film', id, { omit }).commit());
  }
  await assertFails(approvals(child, 'child', 'film', id).commit());
  await assertFails(approvals(parent, 'parent', 'film', id, { stars: 1, balance: 9 }).commit());
  await assertFails(approvals(parent, 'parent', 'film', id, { balance: 2 }).commit());
  await assertFails(approvals(parent, 'parent', 'film', id, { todayFields: { childName: 'Edit' } }).commit());
  await assertFails(approvals(parent, 'parent', 'film', id, { ledgerFields: { reviewedBy: 'child' } }).commit());
  await assertSucceeds(approvals(parent, 'parent', 'film', id).commit());
  assert.deepEqual((await read(child, request('film'))).get('offer'), offer);
  assert.equal((await read(child, today)).get('starBalance'), 3);
  await assertFails(approvals(parent, 'parent', 'film', id, { balance: 0 }).commit());
  await assertFails(updateDoc(doc(parent, ledger(id)), { stars: 1 }));
});

test('Spark.4 requests retain their original price through review and delivery', async () => {
  const parent = client('parent');
  const child = client('child');
  const id = randomUUID();
  await seed({ [request('legacy')]: {
    requestId: id, requestedBy: 'child', requestedAt: Timestamp.fromMillis(0), status: 'pending',
  } });
  await assertSucceeds(updateDoc(doc(parent, catalog('film')), { starCost: 11, revision: 2 }));
  await assertFails(redeem(child, 'film', randomUUID(), { ...offer, starCost: 11 }));
  await assertSucceeds(setDoc(doc(parent, catalog('legacy')), { ...item, starCost: 9 }));
  const deliver = (db, uid) => updateDoc(doc(db, request('legacy')), {
    status: 'delivered', deliveredBy: uid, deliveredAt: serverTimestamp(),
  });
  await assertFails(deliver(parent, 'parent'));
  await assertSucceeds(approvals(parent, 'parent', 'legacy', id, { stars: 4, balance: 6 }).commit());
  await assertFails(deliver(child, 'child'));
  await assertSucceeds(deliver(parent, 'parent'));
  await assertFails(deliver(parent, 'parent'));
  assert.equal((await read(child, request('legacy'))).get('status'), 'delivered');
  assert.equal((await read(child, today)).get('starBalance'), 6);
  assert.equal((await read(child, ledger(id))).get('stars'), 4);
});

test('decline spends no stars and approval races cannot overdraw or reuse a ledger', async () => {
  const parent = client('parent');
  const secondParent = client('second-parent');
  const child = client('child');
  const filmId = randomUUID();
  const popcornId = randomUUID();
  await assertSucceeds(redeem(child, 'film', filmId));
  await assertSucceeds(redeem(child, 'popcorn', popcornId));
  await seed({ [request('duplicate')]: {
    requestId: filmId, status: 'pending', requestedBy: 'child', requestedAt: Timestamp.fromMillis(0), offer,
  } });
  const forged = approvals(parent, 'parent', 'film', filmId);
  forged.update(doc(parent, request('duplicate')), reviewFields('parent', 'approved'));
  await assertFails(forged.commit());
  const results = await Promise.allSettled([
    approvals(parent, 'parent', 'film', filmId).commit(),
    approvals(secondParent, 'second-parent', 'popcorn', popcornId).commit(),
  ]);
  assert.equal(results.filter(result => result.status === 'fulfilled').length, 1);
  const remaining = results[0].status === 'fulfilled' ? 'popcorn' : 'film';
  const outstanding = remaining === 'film' ? filmId : popcornId;
  await assertFails(approvals(parent, 'parent', remaining, outstanding, { balance: -4 }).commit());
  await assertFails(updateDoc(doc(child, request(remaining)), reviewFields('child', 'declined')));
  await assertSucceeds(updateDoc(doc(parent, request(remaining)), reviewFields('parent', 'declined')));
  assert.equal((await read(child, request(remaining))).get('status'), 'declined');
  assert.equal((await read(child, today)).get('starBalance'), 3);
});

test('only terminal requests can roll over and the exact previous request stays immutable', async () => {
  const child = client('child');
  const parent = client('parent');
  const outsider = client('other');
  const first = randomUUID();
  const second = randomUUID();
  await assertSucceeds(redeem(child, 'film', first));
  const pending = (await read(child, request('film'))).data();
  await assertFails(repeat(child, 'film', pending, second));
  await assertSucceeds(updateDoc(doc(parent, request('film')), reviewFields('parent', 'declined')));
  const declined = (await read(child, request('film'))).data();
  await assertFails(redeem(child, 'film', second));
  await assertFails(setDoc(doc(child, history(first)), { ...declined, rewardId: 'film' }));
  await assertFails(repeat(child, 'film', declined, second, { reviewedBy: 'child' }));
  await assertFails(repeat(child, 'film', declined, first));
  const races = await Promise.allSettled([
    repeat(child, 'film', declined, second),
    repeat(child, 'film', declined, randomUUID()),
  ]);
  assert.equal(races.filter(result => result.status === 'fulfilled').length, 1);
  assert.deepEqual((await read(child, history(first))).data(), { ...declined, rewardId: 'film' });
  await assertFails(read(outsider, history(first)));
  await assertFails(getDocsFromServer(collection(child, `${family}/rewardRequestHistory`)));
  assert.equal((await getDocsFromServer(collection(parent, `${family}/rewardRequestHistory`))).size, 1);
  await assertFails(updateDoc(doc(parent, history(first)), { requestedBy: 'parent' }));
  await assertFails(redeem(child, 'popcorn', first));
  assert.equal((await read(child, request('film'))).get('status'), 'pending');
});

test('tracked approval consumes stock and refund restores both the exact debit and one unit once', async () => {
  const parent = client('parent');
  const secondParent = client('second-parent');
  const child = client('child');
  const id = randomUUID();
  await assertFails(updateDoc(doc(parent, catalog('film')), { stock: -1, revision: 2 }));
  await assertSucceeds(updateDoc(doc(parent, catalog('film')), { stock: 0, revision: 2 }));
  await assertFails(redeem(child, 'film', id));
  await assertSucceeds(updateDoc(doc(parent, catalog('film')), { stock: 1, revision: 3 }));
  await assertSucceeds(redeem(child, 'film', id));
  await assertSucceeds(updateDoc(doc(parent, catalog('film')), { stock: 0, revision: 4 }));
  await assertFails(approvals(parent, 'parent', 'film', id, {
    ledgerFields: { stockConsumed: true }, inventory: { stock: -1, revision: 5 },
  }).commit());
  await assertSucceeds(updateDoc(doc(parent, catalog('film')), { stock: 1, revision: 5 }));
  await assertFails(approvals(parent, 'parent', 'film', id, { inventory: { stock: 0, revision: 6 } }).commit());
  await assertFails(approvals(parent, 'parent', 'film', id, { ledgerFields: { stockConsumed: true } }).commit());
  await assertSucceeds(approvals(parent, 'parent', 'film', id, {
    ledgerFields: { stockConsumed: true }, inventory: { stock: 0, revision: 6 },
  }).commit());
  const originalDebit = (await read(child, ledger(id))).data();
  const approved = (await read(child, request('film'))).data();
  await assertFails(repeat(child, 'film', approved, randomUUID()));
  await assertFails(updateDoc(doc(parent, catalog('film')), { stock: null, revision: 7 }));
  await assertFails(updateDoc(doc(parent, catalog('film')), { stock: 1_000_000, revision: 7 }));
  await assertSucceeds(updateDoc(doc(parent, catalog('film')), { starCost: 9, revision: 7 }));
  const inventory = { stock: 1, revision: 8 };
  await assertFails(refunds(child, 'child', 'film', id, { inventory }).commit());
  await assertFails(refunds(parent, 'parent', 'film', id, { stars: 9, balance: 12, inventory }).commit());
  await assertFails(refunds(parent, 'parent', 'film', id).commit());
  await assertFails(refunds(parent, 'parent', 'film', id, { inventory: { stock: 2, revision: 8 } }).commit());
  for (const omit of ['review', 'receipt', 'pointer', 'balance']) {
    await assertFails(refunds(parent, 'parent', 'film', id, { inventory, omit }).commit());
  }
  const results = await Promise.allSettled([
    refunds(parent, 'parent', 'film', id, { inventory }).commit(),
    refunds(secondParent, 'second-parent', 'film', id, { inventory }).commit(),
  ]);
  assert.equal(results.filter(result => result.status === 'fulfilled').length, 1);
  assert.deepEqual((await read(child, ledger(id))).data(), originalDebit);
  assert.equal((await read(child, refund(id))).get('stars'), 7);
  assert.equal((await read(child, request('film'))).get('status'), 'refunded');
  assert.equal((await read(child, catalog('film'))).get('stock'), 1);
  assert.equal((await read(child, today)).get('starBalance'), 10);
  await assertFails(refunds(parent, 'parent', 'film', id, { balance: 17, inventory: { stock: 2, revision: 9 } }).commit());
});

test('legacy approved requests can be refunded without allocating stock, while delivered requests cannot', async () => {
  const parent = client('parent');
  const child = client('child');
  const id = randomUUID();
  const delivered = randomUUID();
  await seed({ [request('legacy')]: {
    requestId: id, requestedBy: 'child', requestedAt: Timestamp.fromMillis(0), status: 'pending',
  } });
  await assertSucceeds(approvals(parent, 'parent', 'legacy', id, { stars: 4, balance: 6 }).commit());
  await assertSucceeds(setDoc(doc(parent, catalog('legacy')), { ...item, stock: 3 }));
  await assertSucceeds(refunds(parent, 'parent', 'legacy', id, { stars: 4 }).commit());
  assert.equal((await read(child, today)).get('starBalance'), 10);
  assert.equal((await read(child, catalog('legacy'))).get('stock'), 3);
  await assertSucceeds(redeem(child, 'film', delivered));
  await assertSucceeds(approvals(parent, 'parent', 'film', delivered).commit());
  await assertSucceeds(updateDoc(doc(parent, request('film')), {
    status: 'delivered', deliveredBy: 'parent', deliveredAt: serverTimestamp(),
  }));
  await assertFails(refunds(parent, 'parent', 'film', delivered).commit());
  const completed = (await read(child, request('film'))).data();
  await assertFails(repeat(child, 'film', completed, randomUUID()));
  await seed({ [today]: { childName: 'Galo', starBalance: 10, tasks: [] } });
  await assertSucceeds(repeat(child, 'film', completed, randomUUID()));
  assert.equal((await read(child, history(delivered))).get('status'), 'delivered');
});

test('a worker claim excludes manual delivery and refunds only for that request', async () => {
  const child = client('child');
  const parent = client('parent');
  const id = randomUUID();
  const lock = `${family}/rewardDeliveryLocks/${id}`;
  await redeem(child, 'film', id);
  await approvals(parent, 'parent', 'film', id).commit();
  await assertFails(setDoc(doc(parent, lock), { target: 3600 }));
  await seed({ [lock]: { target: 3600 } });
  await assertFails(read(child, lock));
  await assertFails(updateDoc(doc(parent, request('film')), {
    status: 'delivered', deliveredBy: 'parent', deliveredAt: serverTimestamp(),
  }));
  await assertFails(refunds(parent, 'parent', 'film', id).commit());
  await env.withSecurityRulesDisabled(context => {
    const batch = writeBatch(context.firestore());
    batch.delete(doc(context.firestore(), lock));
    return batch.commit();
  });
  await assertSucceeds(refunds(parent, 'parent', 'film', id).commit());
});
