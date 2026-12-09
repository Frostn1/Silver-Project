<img align="left" width="190" src="/images/Silver-Logo-2.jpg"/>


<h1>Silver Project</h1>

### Data language used to create better file formatting and dynamic usage.<br><br>![Language](https://img.shields.io/badge/language-Python-6A7FC8.svg?style=for-the-badge)

--- 

* [The Language](#the-language)<br>
* [Installation](#installation)
* [Testing](#testing)
* [Documentation](#docs)
    * [Structs](#structs)
    * [Delta](#delta)
    * [Data Arrays](#data-arrays)
    * [Exports](#exports)
    * [Data Types](#data-types)
    * [Imports](#imports)
    * [Types For Your Code](#types-for-your-code)
    * [Checking JSON](#checking-json)
* [MileStones](#milestones)

---


## <b>The Language</b> 

Its main purpose is to generalize dynamic data written and being able to export it to different file types.

There is a current updated syntax highlighter for the language for vs code.
You can find it at - https://github.com/Frostn1/SilverProject-SyntaxHighlight -.

## <b>Installation</b>
Needs Python 3.8 or newer, nothing else.
```
pip install git+https://github.com/Frostn1/Silver-Project
silver Person.si
```
Each format after `export` writes a file next to it: `.json`, `.yaml`, `.txt` (raw), `.base`, `.ts`, `.schema.json` or `.py` (pydantic).
`silver check Person.si` reports errors without writing anything.
Errors give the line, for example: `line 7: unknown struct Dog`.

## <b>Testing</b>
```
python -m unittest discover -s tests -t .
```

## <b>Docs</b>
The Silver Language is focused on the data itself and how we can manipulate and rewrite it in different ways.

### <b>Structs</b>
You can create various structs that can represents chunks of different data, and have it classified as one unit.
For example we can create a Person struct
```js
struct Person {
    first name,
    last name,
    age = CurrentYear - year of birth,
    year of birth,
}
```
As you can see, we created a new struct named `Person` that holds 4 fields.<br>
The fields names can be what ever you want, and don't have any limitations, this make is so you can have spaces in the name too !<br><br>
The keen eye of you have noticed that the `age` field is a bit special, as it holds a delta, i.e. ( `= CurrentYear - year of birth` ).<br><br>
<hr/>

### <b>Delta</b>
As this language is dynamic and wants to take the load off the user itself, when one or more of the fields is not given when creating a new struct, the lang will try and replace it with a new value, either using a delta or a blank value.<br>
This feature makes it that the structure of the final file export is kept and can be safely read by a 3rd party.

As we can see age field's delta is subtracting the structs in question `year of birth` from an identifier `CurrentYear`.<br>
`CurrentYear` is not a special identifier, but it is just a future reference to a constant that will be presentetd in the chunk part of the code file.<br>
When creating a new Person struct, all of the fields will be initiated with the value given, but if the `age` field will be left empty, the delta will execute with the new data it gathered and create an updated value for it.<br>
A delta is an expression: numbers, `"text"`, the struct's own fields, keys from the data chunk, `+ - * /`, a leading `-` and parentheses, with the usual precedence. A name that spells one of the struct's fields is that field; any other name is a key. It is parsed once when the struct is read, so a delta that names a field the struct doesn't have fails right there, with its line number, even if no instance ever uses it. Deltas can use other deltas; Silver fills them in the order they need.<br><br>

We can see the delta power in action in the following example: 
```js
// Person.si

struct Person {
    first name,
    last name,
    age = CurrentYear - year of birth,
    year of birth,
}

{
    "CurrentYear": 2022,
    "John": Person { first name: "John", last name: "Doe", year of birth: 1998 },
}

export json, yaml, raw
```

Which will export to .json, .yaml .txt files:
```json
// Person.json
{
    "CurrentYear": 2022,
    "John": {
        "first name": "John",
        "last name": "Doe",
        "age": 24,
        "year of birth": 1998
    }
}
```
```yaml
// Person.yaml
CurrentYear: 2022
John:
  first name: John
  last name: Doe
  age: 24
  year of birth: 1998
```
```js
// Person.txt
{
	CurrentYear : 2022,
	John : [ John, Doe, 24, 1998 ]
}
```

As we can see, the Silver code is exported to different file types, while having a special format that related to the file type itself, while that data is up to date with the delta calculation that Silver could deduct.<br>

Futher more, this might have gone unnoticed but Silver will also keep the formatting of struct's keys order when exporting to another file type, as you can see all the key-value pairs in the json file are all have the same order for key-value pair, for better code visibility.

<hr/>

### <b>Data Arrays</b>

As pretty much any developed programming language has arrays, Silver has its own arrays too.<br>
Here we call them `data arrays` ( how unique I know ), as they entire language is centerly on the data itself.<br>
They are written like in most languages: brackets, with commas between values, like `[2022, 2023]`. A trailing comma is fine.<br>

----
<br>
As the Silver language is all about being dynamic and taking the load of the user, all of the data arrays can hold any value that is present in the current code ( i.e. created structs ), and/or primitive types that are present in the language itself ( string, numbers ).

Example for the capabilities of the data arrays in Silver:
```js
struct Person {
    first name,
    last name,
    age = CurrentYear - year of birth,
    year of birth,
}

{
    "CurrentYear": 2022,
    "Data": ["Current Date", "Hello world", Person { first name: "John", last name: "Doe", year of birth: 1998 }, 2017],
}
```

As Silver supports data arrays, ( which are close to how they work in other languages ), it also supports data arrays as values in another array, aka multi dimensional arrays.<br>
It works the same as any other type of value in Silver so far ( Text, Number, Boolean etc... ), and can still be exported to all supported file types.<br>
A simple example of multi dimensional arrays in Silver:
```js
{
    "Dates": ["11.7.2004", ["Silver", [17, false], true, 12.2], 2021],
}

export json, base
```

Which will export to the following json code:
```json
// Json Export Code
{
    "Dates": [
        "11.7.2004",
        [
            "Silver",
            [
                17,
                false
            ],
            true,
            12.2
        ],
        2021
    ]
}
```

And to the new type export ( also known as `base` exporting):
```haskell
// Base Export Code
[ Dates [ Text, [ Text, [ Number, Bool ] : List, Bool, Number ] : List, Number ] : List ]
```

<hr/>

### Exports
As the languages progresses it will have more and more official implemented export file extensions, which may include : json, yaml, raw, base etc...<br>
Inorder to use each export ( including future ones that are not implemented at this point of writing ), you would just need to use the `export` keyword and the file types you want, like `export json, yaml`.<br>
This will create an output file, which will hold the same name as the original file name, but with a different file extension.<br>


`Note : Currently the only supported file extension for exporting are few, but in  the future we plan on implementing a way for other to create their exports, for their own file extensions, either through a specific language api, or through the language itself.
Maybe through another file which will dictate how it is suppose to written in each way you can have.`

#### __Officially supported file exports by Sillver__
Side note, all of the exports will show the same example, to have some uniformity.
```json
// Example.si
struct Person {
    first name,
    last name,
    age = CurrentYear - year of birth,
    year of birth,
}

{
    ano: 2021,
    "CurrentYear": 2022,
    "Data": [true, "Hello world", Person { first name: "John", last name: "Doe", year of birth: 1998 }, 2017],
}
```
- _json_
```json
// Example.json
{
    "ano": [
        2021
    ],
    "CurrentYear": 2022,
    "Data": [
        true,
        "Hello world",
        {
            "first name": "John",
            "last name": "Doe",
            "age": 24,
            "year of birth": 1998
        },
        2017
    ]
}
```
- _yaml_
```yaml
// Example.yaml
ano:
  - 2021
CurrentYear: 2022
Data:
  - true
  - Hello world
  - first name: John
    last name: Doe
    age: 24
    year of birth: 1998
  - 2017
```
- _raw_
```json
// Example.txt
{
	ano : [ 2021 ],
	CurrentYear : 2022,
	Data : [ true, Hello world, [ John, Doe, 24, 1998 ], 2017 ]
}
```
- _base_
Catalogs all of the key's with their values type.<br>
Can be mainly used for debugging.
```json
// Example.base
Person [ first name : Any, last name : Any, age : Any, year of birth : Any ] : Struct
[ ano [ Number ] : List, CurrentYear : Number, Data [ Bool, Text, Person, Number ] : List ]
```

<hr/>

### <b>Data Types</b>

In Silver we have all kind of data types, from primitive ones up to user defined structures ( which are a collection of named defined fields, which can contain data types in them ).<br/>
Primitive data types may include:
- _Number_ - `1`, `-123`, `13.4`
- _String_ - `"Silver"`, `'Lorem'`, `''`
- _Bool_ - `true`, `false`

<hr/>

### <b>Typed Fields</b>
A field can name its type after a `:`: `Text`, `Number`, `Bool`, `List` or a struct name.
Silver stops with an error when a value doesn't match, and a typed field must be given unless it has a formula.
```js
struct Person {
    first name: Text,
    age: Number = CurrentYear - year of birth,
    year of birth,
}
```

### <b>Past Keys</b>
A bare name in a value refers to another key in the file:
```js
{
    "CurrentYear": 2022,
    "Years": [CurrentYear, 2023],
}
```

### <b>Imports</b>
`import` takes the structs of another file, by a path relative to the importing file.
Its data and exports are left out, so a file of shared structs can be imported anywhere.
A file that imports itself, directly or through others, is an error.
```js
import "shapes.si"

{
    "John": Person { first name: "John", year of birth: 1998 },
}
```

### <b>Types For Your Code</b>
The same file can write the types that describe its data, so code that reads the export knows its shape:
```js
export json, ts, schema, pydantic
```
- _ts_ writes `Person.ts` with a TypeScript `interface` per struct, plus `Data` for the whole file.
- _schema_ writes `Person.schema.json`, a JSON Schema (2020-12) for the JSON export, with a `$defs` entry per struct.
- _pydantic_ writes `Person.py`, a Pydantic v2 model per struct. Field names with spaces become `first_name` with `alias="first name"`.

`Text`, `Number`, `Bool` and `List` map to each language's type; a field with no type is `unknown` / `{}` / `Any`.
Extra keys are not allowed, and every field is required, since Silver always writes every field.

### <b>Checking JSON</b>
`silver check` tests files without writing anything:
```
silver check Person.si                                   # the .si file itself
silver check people.json --against Person.si --struct Person   # an object, or a list of them
silver check data.json --against Person.si               # the whole data chunk
```
Problems are listed with where they are, for example `people.json: [1].age: expected Number, got Text`, and the exit code is 1.

<hr/>

## <b>Milestones</b>
### Current
- [ ] Chunks As Data Types
- [ ] Global Constants


### Done

- [x] Data structs<br>
- [x] Export to json, yaml, raw<br>
- [x] Constant data<br>
- [x] Delta Calculation<br>
- [x] Data arrays<br>
- [x] Silver Auto Tester<br>
- [x] Struct Data Arrays as Structs Values<br>
- [x] Export to definitions < Code Info ><br>
- [x] Multi Dimensional Data arrays<br>
- [x] Boolean data type<br>
- [x] Reference Past Keys<br>
- [x] Strict Struct Field Typing<br>
- [x] Errors with line numbers<br>
- [x] pip install and a `silver` command<br>
- [x] Real lexer and parser; deltas run as expression trees<br>
- [x] Imports of other .si files<br>
- [x] TypeScript, JSON Schema and Pydantic exports<br>
- [x] `silver check` for .si and JSON files<br>
- [x] Normal syntax: `struct Name { }`, `Name { field: value }`, commas in arrays<br>


## <b>Similar Projects</b>
- <i><b>The Dhall Configuration Language</b></i><br>
    At - https://github.com/dhall-lang/dhall-lang/blob/master/README.md -
<br>
