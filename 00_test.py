# Program to find factorial of a number using recursion
def factorial(n):
    if n == 0 or n == 1:
        return 1
    else:
        return n * factorial(n - 1) 
    
# Test cases
def test_factorial():   
    assert factorial(0) == 1, "Test case 0 failed"
    assert factorial(1) == 1, "Test case 1 failed"
    assert factorial(2) == 2, "Test case 2 failed"
    assert factorial(3) == 6, "Test case 3 failed"
    assert factorial(4) == 24, "Test case 4 failed"
    assert factorial(5) == 120, "Test case 5 failed"
    assert factorial(6) == 720, "Test case 6 failed"
    print("All test cases passed!")

if __name__ == "__main__":
    test_factorial()
    print("Factorial function is working correctly.")
    # Example usage
    print("Factorial of 5 is:", factorial(5))
    print("Factorial of 6 is:", factorial(6))
    print("Factorial of 7 is:", factorial(7))