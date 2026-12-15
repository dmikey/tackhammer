import csv
from intent import features
negative="""hello there|hey buddy|how's everything|thanks|thank you very much|okay|sure|yes|nope|morning|bye|hey|what is your name|how is it going|who are you|nice|cool|awesome|great|sounds good|all right|hi studio|good morning friend|wait|hold on|no thank you|perfect|just chatting|why did you do that|go ahead|what tools do you have|you there|are you online|good night|help me fix my app|review my changes|add some tests|build a new component|please make it blue|run git status|can we start over|change this to python|create a package.json|debug my script|show me what you wrote|check my work|write a small script|use our repo|open this file|I have a question|let's do something else|can you explain this|what did I ask|forget the last request|how do you work|do you know swift|please don't search|who built you|tell me a joke|help|keep going|run the app"""
positive="""SwiftUI|weather in Boston|MLX 0.28 updates|Apple developer docs|how to install pip|Node.js documentation|Python packaging|best laptops|Boston train times|asyncio tutorial|pandas DataFrame|Apple Silicon benchmarks|local llm research|Seattle forecast|tomorrow's news|bitcoin price|swift concurrency|rust|numpy|recipe for pasta|the history of jazz|fine tuning models|what is photosynthesis|world cup results|Metal shaders|linux kernel|RAG|flights to London|coding agents|express middleware|latest iPhone rumors|distributed systems|how does a compiler work|jupyter notebooks|Mars|Sydney|volcanoes|tides|graphics cards|revenue estimates|macbook reviews|chocolate cake|California parks|election results|japan tourism|budget headphones|concert tickets|coffee|woodworking|yoga|dogs|piano chords|machine learning|best books on design|where is Mount Fuji|football scores|weather|chess openings|spa resorts|macOS shortcuts|ai tools|French cuisine"""
if __name__=='__main__':
    with open('intent-training.csv','w') as file:
        writer=csv.writer(file)
        writer.writerow([*features('sample'),'query'])
        for label,rows in enumerate([negative,positive]):
            for item in rows.split('|'):
                writer.writerow([*features(item).values(),label])
