# API, explained with a restaurant waiter

- **Category**: Data Engineering
- **Difficulty**: beginner
- **Learning Objective**: Understand what an API is and how it works by mapping its components to a familiar restaurant interaction.

## Technical Explanation
An API (Application Programming Interface) is a set of rules that allows one software application to interact with another. The restaurant waiter analogy makes this concrete: the customer (client) reads a menu (documentation) and places an order (request) with the waiter (API). The waiter takes the order to the kitchen (server), which prepares the dish (processes the request) and returns the plated meal (response) to the customer via the waiter. In this mapping, the menu corresponds to the API's endpoint definitions and expected parameters, the order is the HTTP request with method, headers, and payload, the kitchen is the backend logic and database, and the meal is the structured data (usually JSON) returned in the HTTP response. The waiter also handles errors — if the kitchen is out of an ingredient, the waiter communicates that back (HTTP error codes). This analogy covers the full request–response cycle, authentication (the waiter checking a reservation), rate limiting (kitchen capacity), and versioning (menu revisions).

## Key Concepts
- api
- explained
- restaurant
- waiter
- request
- response
- endpoint
- client
- server

## Official References
- [MDN Web Docs: What is an API?](https://developer.mozilla.org/en-US/docs/Learn/JavaScript/Client-side_web_APIs/Introduction)
- [REST API Tutorial: Restaurant Analogy](https://restfulapi.net/rest-api-design-tutorial-with-example/)
