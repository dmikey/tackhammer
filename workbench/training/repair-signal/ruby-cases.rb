# Controlled literals only.
require 'json'
1.upto(120) do |i|
  name = "metric#{i}"
  [
    ['binding',"#{name} + 2","#{name}=#{i}; #{name} + 2",i+2],
    ['argument',"def #{name}(x);x;end;#{name}()","def #{name}(x);x;end;#{name}(#{i})",i],
    ['syntax',"if #{i}>0;#{i}","if #{i}>0;#{i};end",i],
    ['shape',"nil.#{name}","{#{name}:#{i}}[:#{name}]",i],
    ['bounds',"[#{i}].fetch(#{i})","[#{i}].fetch(0)",i],
  ].each do |label,before,after,expected|
    begin
      eval(before)
      raise "Failed to reproduce"
    rescue NameError,ArgumentError,SyntaxError,IndexError => error
      log = "#{error.class}: #{error.message.lines.first.strip}"
    end
    raise "Failed correction" unless eval(after)==expected
    puts JSON.generate({label:label,setup:"",before:before,after:after,expected:expected,log:log,language:"ruby"})
  end
end
