# I want a code for binary search in python
def binary_search(arr, target):
    left, right = 0, len(arr) - 1
    while left <= right:
        mid = (left + right) // 2
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            left = mid + 1
        else:
            right = mid - 1
    return -1


# Test cases
def test_binary_search():
    assert binary_search([1, 2, 3, 4, 5], 3) == 2, "Test case 1 failed"
    assert binary_search([1, 2, 3, 4, 5], 6) == -1, "Test case 2 failed"
    assert binary_search([1, 2, 3, 4, 5], 1) == 0, "Test case 3 failed"
    assert binary_search([1, 2, 3, 4, 5], 5) == 4, "Test case 4 failed"
    assert binary_search([1, 2, 3, 4, 5], 0) == -1, "Test case 5 failed"
    print("All test cases passed!")

if __name__ == "__main__":
    test_binary_search()
    print("Binary search function is working correctly.")
    # Example usage
    print("Binary search of 3 in [1, 2, 3, 4, 5] is:", binary_search([1, 2, 3, 4, 5], 3))
    print("Binary search of 6 in [1, 2, 3, 4, 5] is:", binary_search([1, 2, 3, 4, 5], 6))
    print("Binary search of 1 in [1, 2, 3, 4, 5] is:", binary_search([1, 2, 3, 4, 5], 1))
    print("Binary search of 5 in [1, 2, 3, 4, 5] is:", binary_search([1, 2, 3, 4, 5], 5))
    print("Binary search of 0 in [1, 2, 3, 4, 5] is:", binary_search([1, 2, 3, 4, 5], 0))
    print("This is going to be amazing.")
