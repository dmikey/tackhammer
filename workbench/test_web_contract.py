import unittest
from web_contract import inspect_web

class Flow(unittest.TestCase):
    goal="badge() returns a color string. card(hue) returns HTML showing hue with a link home. GET / shows card. POST /flip invokes rotate() once."
    files={'data.cjs':"""let current = 'Amber';
function badge() {
    return `<b>${current}</b>`;
}""",
    'views.js':"""function card(hue) {
    const shown = hue || 'none';
    return `<form action="/flip"><button>Change</button></form><a href="/flip">Return</a>`;
}""",
    'index.js':"""const { rotate } = require('./data');
if (verb === 'POST' && endpoint === '/flip') {
    response.writeHead(303, {Location: '/'});
}"""}
    def test_projection_and_navigation(self):
        result=inspect_web(self.files,self.goal)
        self.assertIn('return current;',result['data.cjs'])
        self.assertIn('String(shown)',result['views.js'])
        self.assertIn('href="/"',result['views.js'])
        self.assertIn('rotate();',result['index.js'])
        self.assertFalse(inspect_web(result,self.goal))
    def test_ambiguity(self):
        for change in [' POST /flip calls record()', ' POST /flip calls rotate()']:
            self.assertFalse(inspect_web(self.files,self.goal+change))
        self.assertFalse(inspect_web(self.files,'Build a website'))
    def test_existing(self):
        x=inspect_web(self.files,self.goal+' GET /flip renders help.')
        self.assertIn('href="/flip"',x['views.js'])
        self.assertNotIn('data.cjs',inspect_web(self.files,self.goal.replace('string','markup')))
        self.assertNotIn('index.js',inspect_web({**self.files,'index.js':self.files['index.js']+'\nrotate();'},self.goal))
