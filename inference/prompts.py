TRAIN = [
"Explain in simple terms why the sky changes color at sunset.",
"Write a short mystery story about a missing lantern and a dog.",
"Write Python code to merge two sorted lists with type hints and tests.",
"List ten practical ways to improve battery life on a laptop.",
"Generate a markdown table of 20 countries, capitals and currencies.",
"Print the numbers 1 through 60 as a JSON array.",
"Write SQL to create tables for books, authors and loans with keys.",
"Make 15 example CSV rows with id, name, status and city.",
"Explain the difference between memory latency and bandwidth.",
"Translate into Spanish: Every morning we run. Every afternoon we read. Every evening we cook. Every night we sleep.",
"Write a Swift struct for a point and implement addition and subtraction.",
"Generate six HTML cards for apples, pears, grapes, kiwis, peaches and figs with a heading and a paragraph.",
"Describe the steps of a sourdough recipe in plain English.",
"Write a dialogue between a cat and a dolphin about the ocean.",
"Write a React component with buttons for red, green, and blue.",
"Write unit tests for a function that parses ISO dates in Python.",
"Explain how to calculate compound interest with three examples.",
"Create a checklist for packing a tent, food and clothes.",
"Write a poem where each line starts with 'When I was young'.",
"Describe the planets in our solar system in order.",
]
for a,b in [('old','new'),('red','green'),('small','big'),('main','test')]:
    TRAIN += [f'Replace {a} with {b}. Return only the result.\n' + '\n'.join(
        f'item_{i} = {{"group": "{a}", "active": true, "id": {i}}}' for i in range(12))]
TEST = {
'chat':'How does a refrigerator move heat? Give a detailed explanation for a curious teenager.',
'story':'Tell a story about a retired astronaut who discovers a greenhouse on a distant moon.',
'code':'Implement a binary search tree with insert, lookup and traversal in Python.',
'data':'Output JSON containing 20 objects with keys index, product, quantity and price. Use different products.',
'edit':'Change port 8000 to port 9000, preserving everything else. Return just the lines.\n'+'\n'.join(f'server backend_{i} address 10.1.2.{i} port 8000 check interval 30' for i in range(12)),
'copy':'Repeat this paragraph twice exactly, without commentary.\nThe blue boat crossed the harbor at noon. By the old stone bridge, fishermen watched a small white bird circle the bell tower. Nobody spoke until the last sail slipped below the horizon.'
}


def multiline_action(text):
    """Range edits and fenced blocks need their payload after the header."""
    return text.lstrip().startswith(('EDIT ', 'STAGE ', '```'))
