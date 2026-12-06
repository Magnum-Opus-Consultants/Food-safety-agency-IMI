// Live smoke test against the test site (invented data, practice account). Skipped unless LIVE=1:
//   LIVE=1 flutter test test/sync/live_smoke_test.dart
// Signs in, fetches the form, opens today's day at PR-CHARLIE, sets one answer, syncs and checks the server accepted everything.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:imi_inspector/core/api_client.dart';
import 'package:imi_inspector/sync/ids.dart';
import 'package:imi_inspector/sync/imi_services_impl.dart';
import 'package:imi_inspector/sync/store.dart';

void main() {
  final live = Platform.environment['LIVE'] == '1';
  test('live: sign in, open PR-CHARLIE today, answer, sync', () async {
    final imi = ImiServicesImpl(api: ApiClient(), store: MemoryKvStore(), autoSync: false);
    await imi.init();
    final s = await imi.signIn('Ethan', Platform.environment['IMI_E2E_PW'] ?? '') /* never in the source */;
    // ignore: avoid_print
    print('signed in as ${s.displayName} (${s.personId})');
    final ab = (await imi.abattoirs()).firstWhere((a) => a.code == 'PR-CHARLIE');
    final form = await imi.currentForm(ab.id);
    expect(form, isNotNull);
    // ignore: avoid_print
    print('form ${form!['form_code']} v${form['version_no']} (${(form['items'] as List).length} items)');
    final today = saDate(DateTime.now());
    final d = await imi.openDay(ab.id, today);
    await imi.syncNow();
    expect(await imi.notAccepted(), isEmpty, reason: 'day.open refused');
    await imi.setAnswer(d.recordId, 'pre.soap', true);
    await imi.syncNow();
    final na = await imi.notAccepted();
    expect(na, isEmpty, reason: 'refused: $na');
    final after = await imi.day(d.recordId);
    expect(after.data['waiting_to_send'], isEmpty, reason: 'messages still waiting (no answer from the server?)');
    expect(after.data['shown']['pre.soap#1'], isA<int>());
    expect((after.data['server'] as Map)['values']['pre.soap#1'], {'answer': 'yes'});
    // ignore: avoid_print
    print('record ${d.recordId} ($today): pre.soap#1 accepted at ledger number ${after.data['shown']['pre.soap#1']}');
    await imi.signOut(); // revokes this test pass and its device
    await imi.dispose();
  }, skip: live ? false : 'set LIVE=1 to run against the test site', timeout: const Timeout(Duration(minutes: 2)));
}
