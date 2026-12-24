import json
from unittest import TestCase
from unittest.mock import Mock

from goal_readback import SEARCH_LIMIT, readback


class GoalReadbackTests(TestCase):
    def setUp(self):
        self.item = dict(title='Improve sync', team='Rad Ninja',
                         description='Recover endpoint.\n\nTackhammer ref: th-example')
        self.issue = dict(self.item, id='RAD-10', url='https://linear.app/example/issue/rad-10')

    def exchange(self, name, properties, output, **changes):
        self.tool = dict(name=name, digest='schema-digest', read_only=True,
                         schema=dict(properties={key: {} for key in properties}, required=properties))
        self.tool.update(changes)
        return Mock(side_effect=[dict(tools=[self.tool]), dict(failed=False, output=json.dumps(output))])

    def test_known_issue_checks_exact_id_and_normalizes_description(self):
        exchange = self.exchange('get_issue', ['id'], dict(self.issue, description=' '.join(self.item['description'].split())))
        verified = readback(exchange, 3, 'RAD-10', self.item)
        self.assertEqual(verified['identifier'], 'RAD-10')
        exchange.assert_called_with(3, kind='call', name='get_issue', digest='schema-digest',
                                    arguments={'id': 'RAD-10'})
        other = self.exchange('get_issue', ['id'], self.issue)
        self.assertIsNone(readback(other, 3, 'RAD-11', self.item))

    def test_recover_uncertain_write_from_scoped_unique_match(self):
        rows = [self.issue, dict(self.issue, team='Other', id='OTHER-1'),
                dict(self.issue, description='Unrelated duplicate title', id='RAD-9')]
        exchange = self.exchange('list_issues', ['query', 'team', 'limit'], dict(issues=rows, hasNextPage=False))
        self.assertEqual(readback(exchange, 3, None, self.item)['identifier'], 'RAD-10')
        self.assertEqual(exchange.call_args.kwargs['arguments'],
                         dict(query='Improve sync', team='Rad Ninja', limit=SEARCH_LIMIT))

    def test_reject_ambiguous_or_incomplete_search(self):
        for data in [dict(issues=[self.issue, dict(self.issue, id='RAD-11')]),
                     dict(issues=[self.issue], hasNextPage=True),
                     dict(issues=[self.issue], cursor='next'),
                     dict(issues=[self.issue] * SEARCH_LIMIT),
                     dict(issues=[dict(self.issue, team=None, id=None)]),
                     dict(issues=[self.issue, dict(self.issue, description=None)])]:
            with self.subTest(data=data):
                exchange = self.exchange('list_issues', ['query', 'team', 'limit'], data)
                self.assertIsNone(readback(exchange, 3, None, self.item))

    def test_truncated_description_is_expanded_by_id(self):
        listed = self.exchange('list_issues', ['query', 'team', 'limit'],
                               dict(issues=[dict(self.issue, description='Recover endp…')]))
        fetched = self.exchange('get_issue', ['id'], self.issue)
        exchange = Mock(side_effect=[listed(), listed(), fetched(), fetched()])
        self.assertEqual(readback(exchange, 3, None, self.item)['identifier'], 'RAD-10')
        exchange.assert_called_with(3, kind='call', name='get_issue', digest='schema-digest',
                                    arguments={'id': 'RAD-10'})

    def test_never_calls_an_unapproved_tool_or_searches_without_marker(self):
        exchange = self.exchange('get_issue', ['id'], self.issue, read_only=False)
        self.assertIsNone(readback(exchange, 3, 'RAD-10', self.item))
        exchange.assert_called_once()
        exchange.reset_mock()
        self.assertIsNone(readback(exchange, 3, None, dict(self.item, description='No marker.')))
        exchange.assert_not_called()

    def test_generic_task_and_invalid_output(self):
        exchange = self.exchange('get_task', ['taskId'], dict(task=self.issue))
        self.assertIsNotNone(readback(exchange, 3, 'RAD-10', dict(self.item, kind='task')))
        exchange = Mock(side_effect=[dict(tools=[self.tool]), dict(failed=False, output='{"task": {…')])
        self.assertIsNone(readback(exchange, 3, 'RAD-10', dict(self.item, kind='task')))
